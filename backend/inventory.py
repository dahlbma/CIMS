from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from sqlalchemy import select, text
from sqlalchemy.engine import Connection

from .models import (
    Bottle,
    Location,
    SubLocation,
    SubLocationLocationType,
    User,
)


class BottleMoveError(RuntimeError):
    pass


@dataclass(frozen=True)
class BottleMoveResult:
    bottle_id: str
    from_sub_location_id: int
    to_sub_location_id: int
    previous_location_type: str | None
    new_location_type: str | None
    location_type_was_assigned: bool


def resolve_move_location_type(
    *,
    current_location_type: str | None,
    destination_kind: str,
    accepted_location_types: Iterable[str],
    requested_location_type: str | None = None,
) -> tuple[str | None, bool]:
    if destination_kind == "USER":
        if requested_location_type is not None and current_location_type is None:
            raise BottleMoveError(
                "Checkout to a user cannot classify an unclassified bottle; "
                "classify it at a compatible physical destination first."
            )
        if (
            requested_location_type is not None
            and requested_location_type != current_location_type
        ):
            raise BottleMoveError(
                "A classified bottle cannot change location_type as part of "
                "a move."
            )
        return current_location_type, False

    if destination_kind not in {"ROOM", "STORAGE"}:
        raise BottleMoveError(f"Unsupported destination kind: {destination_kind}.")

    accepted = frozenset(accepted_location_types)
    if current_location_type is None:
        if requested_location_type is not None:
            if requested_location_type not in accepted:
                raise BottleMoveError(
                    "The requested location_type is not accepted by this "
                    "physical destination."
                )
            return requested_location_type, True
        if len(accepted) == 1:
            return next(iter(accepted)), True
        raise BottleMoveError(
            "An unclassified bottle requires an explicit location_type when "
            "the physical destination accepts zero or multiple types."
        )

    if requested_location_type is not None and (
        requested_location_type != current_location_type
    ):
        raise BottleMoveError(
            "A classified bottle cannot change location_type as part of a move."
        )
    if current_location_type not in accepted:
        raise BottleMoveError(
            "The bottle location_type is not accepted by this physical "
            "destination."
        )
    return current_location_type, False


def move_bottle(
    connection: Connection,
    *,
    bottle_id: str,
    destination_id: int,
    actor_user_code: str | None = None,
    requested_location_type: str | None = None,
    required_destination_kind: str | None = None,
) -> BottleMoveResult:
    if actor_user_code is not None:
        actor_exists = connection.execute(
            select(User.user_code).where(
                User.user_code == actor_user_code,
                User.is_active.is_(True),
            )
        ).first()
        if actor_exists is None:
            raise BottleMoveError(
                f"Actor user {actor_user_code!r} does not exist or is inactive."
            )

    bottle = connection.execute(
        select(
            Bottle.sub_location_id,
            Bottle.location_type,
            Bottle.status,
            SubLocation.kind.label("current_destination_kind"),
        )
        .join(SubLocation, SubLocation.id == Bottle.sub_location_id)
        .where(Bottle.bottle_id == bottle_id)
        .with_for_update()
    ).mappings().first()
    if bottle is None:
        raise BottleMoveError(f"Bottle {bottle_id!r} does not exist.")

    source_id = int(bottle["sub_location_id"])
    if source_id == destination_id:
        raise BottleMoveError("The bottle is already at this sub-location.")

    destination = connection.execute(
        select(SubLocation.id, SubLocation.kind, SubLocation.user_code)
        .join(Location, Location.id == SubLocation.location_id)
        .where(
            SubLocation.id == destination_id,
            SubLocation.is_active.is_(True),
            Location.is_active.is_(True),
        )
        .with_for_update()
    ).mappings().first()
    if destination is None:
        raise BottleMoveError(
            f"Sub-location {destination_id} does not exist or is inactive."
        )

    destination_kind = str(destination["kind"])
    if (
        destination_kind == "USER"
        and connection.execute(
            select(User.user_code).where(
                User.user_code == destination["user_code"],
                User.is_active.is_(True),
            )
        ).first()
        is None
    ):
        raise BottleMoveError(
            "The destination user does not exist or is inactive."
        )
    if (
        required_destination_kind == "USER"
        and destination_kind != "USER"
    ):
        raise BottleMoveError("Checkout requires a USER destination.")
    if (
        required_destination_kind == "PHYSICAL"
        and destination_kind == "USER"
    ):
        raise BottleMoveError(
            "Check-in requires a ROOM or STORAGE destination."
        )
    if requested_location_type is not None:
        requested_type_exists = connection.execute(
            text(
                """
                SELECT 1
                FROM location_types
                WHERE code = :requested_location_type
                  AND is_active = 1
                """
            ),
            {"requested_location_type": requested_location_type},
        ).first()
        if requested_type_exists is None:
            raise BottleMoveError(
                f"Unknown location_type: {requested_location_type!r}."
            )
    accepted_location_types = {
        str(row["location_type"])
        for row in connection.execute(
            select(SubLocationLocationType.location_type)
            .where(
                SubLocationLocationType.sub_location_id == destination_id
            )
            .with_for_update()
        ).mappings()
    }
    previous_location_type = (
        str(bottle["location_type"])
        if bottle["location_type"] is not None
        else None
    )
    new_location_type, assigned = resolve_move_location_type(
        current_location_type=previous_location_type,
        destination_kind=destination_kind,
        accepted_location_types=accepted_location_types,
        requested_location_type=requested_location_type,
    )

    previous_status = str(bottle["status"])
    if previous_status in {"DISCARDED", "MISSING"}:
        new_status = previous_status
    elif destination_kind == "USER":
        new_status = "CHECKED_OUT"
    else:
        new_status = "AVAILABLE"

    event_type = (
        "CHECKED_OUT"
        if destination_kind == "USER"
        else (
            "CHECKED_IN"
            if bottle["current_destination_kind"] == "USER"
            else "MOVED"
        )
    )
    note = (
        "Assigned location_type from the destination's single accepted type."
        if assigned and requested_location_type is None
        else (
            "Assigned the explicitly requested location_type during move."
            if assigned
            else None
        )
    )

    connection.execute(
        text(
            """
            UPDATE bottles
            SET
                sub_location_id = :destination_id,
                location_type = :new_location_type,
                status = :new_status
            WHERE bottle_id = :bottle_id
            """
        ),
        {
            "bottle_id": bottle_id,
            "destination_id": destination_id,
            "new_location_type": new_location_type,
            "new_status": new_status,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO bottle_events (
                bottle_id,
                event_type,
                actor_user_code,
                from_sub_location_id,
                to_sub_location_id,
                previous_status,
                new_status,
                previous_location_type,
                new_location_type,
                note
            ) VALUES (
                :bottle_id,
                :event_type,
                :actor_user_code,
                :source_id,
                :destination_id,
                :previous_status,
                :new_status,
                :previous_location_type,
                :new_location_type,
                :note
            )
            """
        ),
        {
            "bottle_id": bottle_id,
            "event_type": event_type,
            "actor_user_code": actor_user_code,
            "source_id": source_id,
            "destination_id": destination_id,
            "previous_status": previous_status,
            "new_status": new_status,
            "previous_location_type": previous_location_type,
            "new_location_type": new_location_type,
            "note": note,
        },
    )
    return BottleMoveResult(
        bottle_id=bottle_id,
        from_sub_location_id=source_id,
        to_sub_location_id=destination_id,
        previous_location_type=previous_location_type,
        new_location_type=new_location_type,
        location_type_was_assigned=assigned,
    )

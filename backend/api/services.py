from __future__ import annotations

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from backend.inventory import BottleMoveResult, move_bottle
from backend.models import (
    Bottle,
    BottleEvent,
    Compound,
    Location,
    LocationType,
    SubLocation,
    SubLocationLocationType,
    User,
)

from .schemas import (
    BottleEventRead,
    BottleMoveResponse,
    BottleRead,
    CompoundRead,
    LocationRead,
    LocationTypeRead,
    SubLocationRead,
    UserRead,
)


class ResourceNotFoundError(RuntimeError):
    pass


def list_compounds(
    session: Session,
    *,
    search: str | None,
    limit: int,
    offset: int,
) -> tuple[list[CompoundRead], int]:
    query = select(Compound).where(Compound.is_active.is_(True))
    if search:
        pattern = f"%{search.strip()}%"
        query = query.where(
            or_(
                Compound.name.ilike(pattern),
                Compound.cas_number.ilike(pattern),
                Compound.cims_id == (
                    int(search) if search.strip().isdigit() else -1
                ),
            )
        )
    total = _count(session, query)
    rows = session.scalars(
        query.order_by(Compound.name, Compound.cims_id).limit(limit).offset(
            offset
        )
    ).all()
    return [CompoundRead.model_validate(row) for row in rows], total


def get_compound(session: Session, cims_id: int) -> CompoundRead:
    row = session.get(Compound, cims_id)
    if row is None:
        raise ResourceNotFoundError(f"Compound {cims_id} was not found.")
    return CompoundRead.model_validate(row)


def list_bottles(
    session: Session,
    *,
    cims_id: int | None,
    sub_location_id: int | None,
    location_type: str | None,
    status_filter: str | None,
    limit: int,
    offset: int,
) -> tuple[list[BottleRead], int]:
    query = (
        select(Bottle)
        .options(
            joinedload(Bottle.compound),
            joinedload(Bottle.sub_location),
        )
    )
    if cims_id is not None:
        query = query.where(Bottle.cims_id == cims_id)
    if sub_location_id is not None:
        query = query.where(Bottle.sub_location_id == sub_location_id)
    if location_type is not None:
        query = query.where(Bottle.location_type == location_type)
    if status_filter is not None:
        query = query.where(Bottle.status == status_filter)
    total = _count(session, query)
    rows = session.scalars(
        query.order_by(Bottle.bottle_id).limit(limit).offset(offset)
    ).unique().all()
    return [BottleRead.model_validate(row) for row in rows], total


def get_bottle(session: Session, bottle_id: str) -> BottleRead:
    row = session.scalars(
        select(Bottle)
        .where(Bottle.bottle_id == bottle_id)
        .options(
            joinedload(Bottle.compound),
            joinedload(Bottle.sub_location),
        )
    ).unique().first()
    if row is None:
        raise ResourceNotFoundError(f"Bottle {bottle_id!r} was not found.")
    return BottleRead.model_validate(row)


def list_bottle_events(
    session: Session,
    *,
    bottle_id: str,
    limit: int,
    offset: int,
) -> tuple[list[BottleEventRead], int]:
    if session.get(Bottle, bottle_id) is None:
        raise ResourceNotFoundError(f"Bottle {bottle_id!r} was not found.")
    query = select(BottleEvent).where(BottleEvent.bottle_id == bottle_id)
    total = _count(session, query)
    rows = session.scalars(
        query.order_by(BottleEvent.occurred_at.desc(), BottleEvent.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [BottleEventRead.model_validate(row) for row in rows], total


def list_locations(
    session: Session,
    *,
    limit: int,
    offset: int,
) -> tuple[list[LocationRead], int]:
    query = select(Location).where(Location.is_active.is_(True))
    total = _count(session, query)
    rows = session.scalars(
        query.order_by(Location.name, Location.id).limit(limit).offset(offset)
    ).all()
    return [LocationRead.model_validate(row) for row in rows], total


def list_sub_locations(
    session: Session,
    *,
    location_id: int | None,
    user_code: str | None,
    bottle_id: str | None,
    limit: int,
    offset: int,
) -> tuple[list[SubLocationRead], int]:
    query = (
        select(SubLocation)
        .where(SubLocation.is_active.is_(True))
        .options(selectinload(SubLocation.accepted_types))
    )
    if location_id is not None:
        query = query.where(SubLocation.location_id == location_id)
    if user_code is not None:
        query = query.where(SubLocation.user_code == user_code)
    if bottle_id is not None:
        bottle = session.get(Bottle, bottle_id)
        if bottle is None:
            raise ResourceNotFoundError(
                f"Bottle {bottle_id!r} was not found."
            )
        if bottle.location_type is not None:
            compatible = select(
                SubLocationLocationType.sub_location_id
            ).where(
                SubLocationLocationType.location_type
                == bottle.location_type
            )
            query = query.where(
                or_(
                    SubLocation.kind == "USER",
                    SubLocation.id.in_(compatible),
                )
            )
    total = _count(session, query)
    rows = session.scalars(
        query.order_by(SubLocation.kind, SubLocation.name, SubLocation.id)
        .limit(limit)
        .offset(offset)
    ).unique().all()
    return [SubLocationRead.model_validate(row) for row in rows], total


def list_location_types(session: Session) -> list[LocationTypeRead]:
    rows = session.scalars(
        select(LocationType)
        .where(LocationType.is_active.is_(True))
        .order_by(LocationType.display_name, LocationType.code)
    ).all()
    return [LocationTypeRead.model_validate(row) for row in rows]


def list_users(
    session: Session,
    *,
    limit: int,
    offset: int,
) -> tuple[list[UserRead], int]:
    query = select(User).where(User.is_active.is_(True))
    total = _count(session, query)
    rows = session.scalars(
        query.order_by(User.display_name, User.user_code)
        .limit(limit)
        .offset(offset)
    ).all()
    return [UserRead.model_validate(row) for row in rows], total


def move_inventory_bottle(
    session: Session,
    *,
    bottle_id: str,
    destination_id: int,
    requested_location_type: str | None,
    actor_user_code: str,
) -> BottleMoveResponse:
    result = _move_with_connection(
        session,
        bottle_id=bottle_id,
        destination_id=destination_id,
        requested_location_type=requested_location_type,
        actor_user_code=actor_user_code,
    )
    session.commit()
    return BottleMoveResponse.model_validate(result)


def _move_with_connection(
    session: Session,
    **kwargs,
) -> BottleMoveResult:
    return move_bottle(session.connection(), **kwargs)


def _count(session: Session, query: Select) -> int:
    count_query = select(func.count()).select_from(query.order_by(None).subquery())
    return int(session.scalar(count_query) or 0)

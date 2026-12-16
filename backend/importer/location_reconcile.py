from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Mapping, Sequence

from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError

from backend.inventory import BottleMoveError, move_bottle
from backend.settings import DatabaseConfigurationError, database_url

from .mysql import ImportDatabaseError, InventoryImporter
from .source import (
    InventoryRow,
    ParsedInventory,
    SourceValidationError,
    parse_inventory,
    physical_destination_key,
    user_code_for_row,
)


DEFAULT_PREVIOUS_INVENTORY = Path(
    "import/CBCS-YEARINVENTORY_2026-12-03-123400_2026.csv"
)
DEFAULT_INVENTORY = Path(
    "import/CBCS-YEARINVENTORY_2026-12-16_2026.csv"
)


class LocationReconciliationError(RuntimeError):
    pass


@dataclass(frozen=True)
class SourceDestination:
    kind: str
    source_id: int | str

    @property
    def display(self) -> str:
        return f"{self.kind}:{self.source_id}"


@dataclass(frozen=True)
class LocationMove:
    bottle_id: str
    previous: SourceDestination
    target: SourceDestination
    target_row: InventoryRow


@dataclass(frozen=True)
class LocationDelta:
    moves: tuple[LocationMove, ...]
    added_bottle_ids: tuple[str, ...]
    added_rows: tuple[InventoryRow, ...]
    removed_bottle_ids: tuple[str, ...]


@dataclass(frozen=True)
class StorageDefinition:
    destination: SourceDestination
    room_id: int
    name: str
    barcode: str | None
    accepted_location_types: tuple[str, ...]


@dataclass(frozen=True)
class BottleState:
    bottle_id: str
    sub_location_id: int
    location_type: str | None
    status: str
    current_kind: str
    import_batch_id: int | None
    import_row_number: int | None


@dataclass(frozen=True)
class DestinationState:
    destination: SourceDestination
    sub_location_id: int | None
    active: bool
    accepted_location_types: frozenset[str]
    storage_definition: StorageDefinition | None


@dataclass(frozen=True)
class PlannedMove:
    move: LocationMove
    bottle: BottleState
    destination: DestinationState
    unresolved_location_type: bool


@dataclass(frozen=True)
class ReconciliationPlan:
    bottle_states: dict[str, BottleState]
    destinations: dict[SourceDestination, DestinationState]
    pending_moves: tuple[PlannedMove, ...]
    already_at_target: tuple[str, ...]
    pending_additions: tuple[InventoryRow, ...]
    existing_additions: tuple[str, ...]
    current_batch_id: int | None


def build_location_delta(
    previous: ParsedInventory,
    current: ParsedInventory,
) -> LocationDelta:
    if previous.has_errors or current.has_errors:
        raise LocationReconciliationError(
            "Both inventory snapshots must pass source validation."
        )

    previous_rows = _materializable_rows_by_transaction(previous)
    current_rows = _materializable_rows_by_transaction(current)
    previous_bottles = {
        str(row.bottle_id): row
        for row in previous_rows.values()
    }
    current_bottles = {
        str(row.bottle_id): row
        for row in current_rows.values()
    }

    moves = []
    for key in sorted(set(previous_rows) & set(current_rows)):
        previous_row = previous_rows[key]
        current_row = current_rows[key]
        if previous_row.bottle_id != current_row.bottle_id:
            raise LocationReconciliationError(
                "Location reconciliation cannot handle a changed barcode for "
                f"transaction {key[0]}/{key[1]}: "
                f"{previous_row.bottle_id!r} -> {current_row.bottle_id!r}."
            )
        previous_destination = _source_destination(previous_row)
        target_destination = _source_destination(current_row)
        if previous_destination == target_destination:
            continue
        moves.append(
            LocationMove(
                bottle_id=str(current_row.bottle_id),
                previous=previous_destination,
                target=target_destination,
                target_row=current_row,
            )
        )

    moves.sort(key=lambda move: _barcode_sort_key(move.bottle_id))
    added = tuple(
        sorted(
            set(current_bottles) - set(previous_bottles),
            key=_barcode_sort_key,
        )
    )
    removed = tuple(
        sorted(
            set(previous_bottles) - set(current_bottles),
            key=_barcode_sort_key,
        )
    )
    return LocationDelta(
        moves=tuple(moves),
        added_bottle_ids=added,
        added_rows=tuple(current_bottles[bottle_id] for bottle_id in added),
        removed_bottle_ids=removed,
    )


def inspect_reconciliation(
    connection: Connection,
    previous: ParsedInventory,
    current: ParsedInventory,
    delta: LocationDelta,
) -> ReconciliationPlan:
    _require_imported_baseline(connection, previous)
    storage_definitions = _storage_definitions(current)
    destinations: dict[SourceDestination, DestinationState] = {}

    target_destinations = {
        move.target
        for move in delta.moves
    } | {
        _source_destination(row)
        for row in delta.added_rows
    }
    for destination in sorted(
        target_destinations,
        key=lambda item: (item.kind, str(item.source_id)),
    ):
        state = _destination_state(
            connection,
            destination,
            storage_definitions,
        )
        destinations[destination] = state

    bottle_states = {
        bottle_id: _bottle_state(connection, bottle_id)
        for bottle_id in (move.bottle_id for move in delta.moves)
    }
    pending_moves = []
    already_at_target = []
    for move in delta.moves:
        bottle = bottle_states[move.bottle_id]
        destination = destinations[move.target]
        if (
            destination.sub_location_id is not None
            and bottle.sub_location_id == destination.sub_location_id
        ):
            already_at_target.append(move.bottle_id)
            continue
        unresolved = _move_mode(
            move,
            bottle,
            destination,
        )
        pending_moves.append(
            PlannedMove(
                move=move,
                bottle=bottle,
                destination=destination,
                unresolved_location_type=unresolved,
            )
        )

    for row in delta.added_rows:
        _validate_new_bottle_destination(
            row,
            destinations[_source_destination(row)],
        )

    existing_addition_ids = _existing_bottle_ids(
        connection,
        delta.added_bottle_ids,
    )
    pending_additions = tuple(
        row
        for row in delta.added_rows
        if str(row.bottle_id) not in existing_addition_ids
    )
    current_batch = _source_batch(connection, current)
    if current_batch is not None and current_batch["status"] != "IMPORTED":
        raise LocationReconciliationError(
            "The current inventory already has an import batch with status "
            f"{current_batch['status']!r}."
        )
    if pending_additions and current_batch is not None:
        raise LocationReconciliationError(
            "The current inventory is already recorded as IMPORTED, but "
            f"{len(pending_additions)} added bottle(s) are missing."
        )
    if pending_additions and existing_addition_ids:
        raise LocationReconciliationError(
            "Only part of the new source bottles exists in CIMS; refusing to "
            "overwrite or partially import the delta."
        )

    return ReconciliationPlan(
        bottle_states=bottle_states,
        destinations=destinations,
        pending_moves=tuple(pending_moves),
        already_at_target=tuple(already_at_target),
        pending_additions=pending_additions,
        existing_additions=tuple(
            sorted(existing_addition_ids, key=_barcode_sort_key)
        ),
        current_batch_id=(
            int(current_batch["id"])
            if current_batch is not None
            else None
        ),
    )


def reconcile_locations(
    engine: Engine,
    *,
    previous: ParsedInventory,
    current: ParsedInventory,
    commit: bool,
) -> dict[str, object]:
    delta = build_location_delta(previous, current)
    if not commit:
        with engine.connect() as connection:
            plan = inspect_reconciliation(
                connection,
                previous,
                current,
                delta,
            )
        return _report(previous, current, delta, plan, committed=False)

    created_locations: list[dict[str, object]] = []
    activated_locations: list[dict[str, object]] = []
    moved: list[dict[str, object]] = []
    added: list[str] = []
    addition_batch_id: int | None = None
    with engine.begin() as connection:
        plan = inspect_reconciliation(
            connection,
            previous,
            current,
            delta,
        )
        destination_ids = _prepare_destinations(
            connection,
            plan.destinations,
            created_locations,
            activated_locations,
        )

        for planned in plan.pending_moves:
            bottle = _bottle_state(
                connection,
                planned.move.bottle_id,
                for_update=True,
            )
            destination_id = destination_ids[planned.move.target]
            if bottle.sub_location_id == destination_id:
                continue

            unresolved = _move_mode(
                planned.move,
                bottle,
                planned.destination,
            )
            if unresolved:
                event_type, new_status = _move_unclassified_bottle(
                    connection,
                    bottle,
                    destination_id,
                    current.source_path.name,
                )
                moved.append(
                    {
                        "bottle_id": planned.move.bottle_id,
                        "event_type": event_type,
                        "new_status": new_status,
                        "unclassified": True,
                    }
                )
                continue

            try:
                result = move_bottle(
                    connection,
                    bottle_id=planned.move.bottle_id,
                    destination_id=destination_id,
                    requested_location_type=(
                        planned.move.target_row.location_type
                        if (
                            bottle.location_type is None
                            and planned.move.target.kind != "USER"
                        )
                        else None
                    ),
                )
            except BottleMoveError as exc:
                raise LocationReconciliationError(
                    f"Cannot move bottle {planned.move.bottle_id!r}: {exc}"
                ) from exc
            event_type = _annotate_latest_move_event(
                connection,
                bottle_id=planned.move.bottle_id,
                destination_id=destination_id,
                source_file=current.source_path.name,
            )
            moved.append(
                {
                    "bottle_id": planned.move.bottle_id,
                    "event_type": event_type,
                    "new_status": (
                        bottle.status
                        if bottle.status in {"DISCARDED", "MISSING"}
                        else (
                            "CHECKED_OUT"
                            if planned.move.target.kind == "USER"
                            else "AVAILABLE"
                        )
                    ),
                    "unclassified": False,
                    "location_type_assigned": (
                        result.location_type_was_assigned
                    ),
                }
            )

        expected = {
            move.bottle_id: destination_ids[move.target]
            for move in delta.moves
            if move.bottle_id not in plan.already_at_target
        }
        for bottle_id, expected_destination_id in expected.items():
            actual_destination_id = connection.execute(
                text(
                    """
                    SELECT sub_location_id
                    FROM bottles
                    WHERE bottle_id = :bottle_id
                    """
                ),
                {"bottle_id": bottle_id},
            ).scalar_one()
            if int(actual_destination_id) != expected_destination_id:
                raise LocationReconciliationError(
                    f"Post-move verification failed for {bottle_id!r}."
                )

        if plan.pending_additions:
            addition_inventory = _addition_inventory(
                current,
                plan.pending_additions,
            )
            try:
                addition_batch_id = InventoryImporter(
                    engine
                ).commit_in_transaction(connection, addition_inventory)
            except ImportDatabaseError as exc:
                raise LocationReconciliationError(
                    f"Cannot import new source bottles: {exc}"
                ) from exc
            _annotate_reconciliation_batch(
                connection,
                batch_id=addition_batch_id,
                current=current,
                delta=delta,
                pending_additions=plan.pending_additions,
                committed_moves=len(moved),
            )
            for row in plan.pending_additions:
                bottle_id = str(row.bottle_id)
                imported = connection.execute(
                    text(
                        """
                        SELECT import_batch_id, import_row_number
                        FROM bottles
                        WHERE bottle_id = :bottle_id
                        """
                    ),
                    {"bottle_id": bottle_id},
                ).mappings().first()
                if (
                    imported is None
                    or int(imported["import_batch_id"])
                    != addition_batch_id
                    or int(imported["import_row_number"])
                    != row.row_number
                ):
                    raise LocationReconciliationError(
                        "Post-import verification failed for "
                        f"{bottle_id!r}."
                    )
                added.append(bottle_id)

    report = _report(previous, current, delta, plan, committed=True)
    report["created_storage_locations"] = created_locations
    report["activated_storage_locations"] = activated_locations
    report["moved"] = moved
    report["imported_new_bottles"] = added
    report["new_bottle_import_batch_id"] = addition_batch_id
    return report


def _materializable_rows_by_transaction(
    inventory: ParsedInventory,
) -> dict[tuple[str, str], InventoryRow]:
    return {
        (row.value("Year"), row.value("transid")): row
        for row in inventory.rows
        if (
            row.record_kind == "BOTTLE"
            and row.is_materializable
            and row.bottle_id is not None
            and row.value("transid")
        )
    }


def _source_destination(row: InventoryRow) -> SourceDestination:
    user_code = user_code_for_row(row.values)
    if user_code is not None:
        return SourceDestination("USER", user_code)
    destination = physical_destination_key(row.values)
    if destination is None:
        raise LocationReconciliationError(
            f"Bottle {row.bottle_id!r} has no resolvable source destination."
        )
    return SourceDestination(*destination)


def _storage_definitions(
    inventory: ParsedInventory,
) -> dict[SourceDestination, StorageDefinition]:
    grouped: dict[SourceDestination, list[InventoryRow]] = defaultdict(list)
    for row in inventory.rows:
        destination = physical_destination_key(row.values)
        if destination is not None and destination[0] == "STORAGE":
            grouped[SourceDestination(*destination)].append(row)

    definitions = {}
    for destination, rows in grouped.items():
        values = {
            (
                int(row.value("Roomid")),
                row.value("Storage"),
                row.nullable("StorageBarcodeId"),
            )
            for row in rows
        }
        if len(values) != 1:
            raise LocationReconciliationError(
                "Conflicting source definitions for "
                f"{destination.display}: "
                f"{sorted(values, key=lambda value: repr(value))!r}."
            )
        room_id, name, barcode = next(iter(values))
        definitions[destination] = StorageDefinition(
            destination=destination,
            room_id=room_id,
            name=name,
            barcode=barcode,
            accepted_location_types=tuple(
                sorted(
                    {
                        str(row.location_type)
                        for row in rows
                        if row.location_type is not None
                    }
                )
            ),
        )
    return definitions


def _validate_new_bottle_destination(
    row: InventoryRow,
    destination: DestinationState,
) -> None:
    if destination.destination.kind == "USER":
        return
    if (
        row.location_type is not None
        and row.location_type not in destination.accepted_location_types
    ):
        raise LocationReconciliationError(
            f"New bottle {row.bottle_id!r} has location type "
            f"{row.location_type!r}, which is not accepted at "
            f"{destination.destination.display}."
        )


def _existing_bottle_ids(
    connection: Connection,
    bottle_ids: Sequence[str],
) -> set[str]:
    if not bottle_ids:
        return set()
    return {
        str(value)
        for value in connection.execute(
            text(
                """
                SELECT bottle_id
                FROM bottles
                WHERE bottle_id IN :bottle_ids
                """
            ).bindparams(bindparam("bottle_ids", expanding=True)),
            {"bottle_ids": list(bottle_ids)},
        ).scalars()
    }


def _source_batch(
    connection: Connection,
    inventory: ParsedInventory,
) -> Mapping[str, object] | None:
    row = connection.execute(
        text(
            """
            SELECT id, status, total_rows, summary
            FROM import_batches
            WHERE file_sha256 = :file_sha256
            """
        ),
        {"file_sha256": inventory.file_sha256},
    ).mappings().first()
    return row


def _addition_inventory(
    current: ParsedInventory,
    rows: Sequence[InventoryRow],
) -> ParsedInventory:
    required_user_codes = {
        code
        for row in rows
        if (code := user_code_for_row(row.values)) is not None
    }
    definitions = tuple(
        definition
        for definition in current.users.definitions
        if definition.code in required_user_codes
    )
    missing_codes = required_user_codes - {
        definition.code
        for definition in definitions
    }
    if missing_codes:
        raise LocationReconciliationError(
            "New source bottles reference users missing from the configured "
            f"user catalog: {sorted(missing_codes)!r}."
        )
    user_catalog = replace(
        current.users,
        definitions=definitions,
        new_codes=tuple(
            code
            for code in current.users.new_codes
            if code in required_user_codes
        ),
        aliases=tuple(
            alias
            for alias in current.users.aliases
            if alias[0] in required_user_codes
        ),
        candidate_codes=frozenset(required_user_codes),
        issues=tuple(
            issue
            for issue in current.users.issues
            if issue.field in required_user_codes
        ),
    )
    return replace(
        current,
        rows=tuple(rows),
        users=user_catalog,
        global_issues=(),
    )


def _annotate_reconciliation_batch(
    connection: Connection,
    *,
    batch_id: int,
    current: ParsedInventory,
    delta: LocationDelta,
    pending_additions: Sequence[InventoryRow],
    committed_moves: int,
) -> None:
    existing_summary = connection.execute(
        text(
            """
            SELECT summary
            FROM import_batches
            WHERE id = :batch_id
            """
        ),
        {"batch_id": batch_id},
    ).scalar_one()
    if isinstance(existing_summary, str):
        summary = json.loads(existing_summary)
    elif isinstance(existing_summary, dict):
        summary = dict(existing_summary)
    else:
        summary = {}
    summary.update(
        {
            "reconciliation_mode": "LOCATIONS_AND_NEW_BOTTLES",
            "source_total_rows": len(current.rows),
            "processed_source_rows": len(pending_additions),
            "location_changes_in_source": len(delta.moves),
            "location_changes_committed": committed_moves,
            "new_bottle_ids": [
                str(row.bottle_id)
                for row in pending_additions
            ],
        }
    )
    connection.execute(
        text(
            """
            UPDATE import_batches
            SET summary = CAST(:summary AS JSON)
            WHERE id = :batch_id
            """
        ),
        {
            "batch_id": batch_id,
            "summary": json.dumps(
                summary,
                ensure_ascii=False,
                separators=(",", ":"),
            ),
        },
    )


def _require_imported_baseline(
    connection: Connection,
    previous: ParsedInventory,
) -> None:
    imported = connection.execute(
        text(
            """
            SELECT id, status
            FROM import_batches
            WHERE file_sha256 = :file_sha256
            """
        ),
        {"file_sha256": previous.file_sha256},
    ).mappings().first()
    if imported is None:
        raise LocationReconciliationError(
            "The previous inventory SHA-256 is not present in import_batches. "
            "Import that file first or select the correct previous snapshot."
        )
    if imported["status"] != "IMPORTED":
        raise LocationReconciliationError(
            "The matching baseline import exists with status "
            f"{imported['status']!r}, not 'IMPORTED'."
        )


def _destination_state(
    connection: Connection,
    destination: SourceDestination,
    storage_definitions: dict[SourceDestination, StorageDefinition],
) -> DestinationState:
    if destination.kind == "USER":
        row = connection.execute(
            text(
                """
                SELECT id, is_active
                FROM sub_locations
                WHERE kind = 'USER'
                  AND user_code = :source_id
                """
            ),
            {"source_id": destination.source_id},
        ).mappings().first()
        if row is None:
            raise LocationReconciliationError(
                f"Missing USER sub-location {destination.display}."
            )
        if not row["is_active"]:
            raise LocationReconciliationError(
                f"USER sub-location {destination.display} is inactive."
            )
        return DestinationState(
            destination=destination,
            sub_location_id=int(row["id"]),
            active=True,
            accepted_location_types=frozenset(),
            storage_definition=None,
        )

    if destination.kind == "STORAGE":
        row = connection.execute(
            text(
                """
                SELECT id, is_active
                FROM sub_locations
                WHERE kind = 'STORAGE'
                  AND source_storage_id = :source_id
                """
            ),
            {"source_id": int(destination.source_id)},
        ).mappings().first()
        definition = storage_definitions.get(destination)
        if definition is None:
            raise LocationReconciliationError(
                f"The current source does not define {destination.display}."
            )
        accepted_types = set(definition.accepted_location_types)
        if row is None:
            return DestinationState(
                destination=destination,
                sub_location_id=None,
                active=False,
                accepted_location_types=frozenset(accepted_types),
                storage_definition=definition,
            )
        existing_types = {
            str(value[0])
            for value in connection.execute(
                text(
                    """
                    SELECT location_type
                    FROM sub_location_location_types
                    WHERE sub_location_id = :sub_location_id
                    """
                ),
                {"sub_location_id": int(row["id"])},
            )
        }
        return DestinationState(
            destination=destination,
            sub_location_id=int(row["id"]),
            active=bool(row["is_active"]),
            accepted_location_types=frozenset(
                accepted_types | existing_types
            ),
            storage_definition=definition,
        )

    if destination.kind == "ROOM":
        row = connection.execute(
            text(
                """
                SELECT id, is_active
                FROM sub_locations
                WHERE kind = 'ROOM'
                  AND source_room_id = :source_id
                """
            ),
            {"source_id": int(destination.source_id)},
        ).mappings().first()
        if row is None:
            raise LocationReconciliationError(
                f"ROOM sub-location {destination.display} is missing; a full "
                "inventory import is required to create a new room."
            )
        if not row["is_active"]:
            raise LocationReconciliationError(
                f"ROOM sub-location {destination.display} is inactive."
            )
        accepted_types = {
            str(value[0])
            for value in connection.execute(
                text(
                    """
                    SELECT location_type
                    FROM sub_location_location_types
                    WHERE sub_location_id = :sub_location_id
                    """
                ),
                {"sub_location_id": int(row["id"])},
            )
        }
        return DestinationState(
            destination=destination,
            sub_location_id=int(row["id"]),
            active=True,
            accepted_location_types=frozenset(accepted_types),
            storage_definition=None,
        )

    raise LocationReconciliationError(
        f"Unsupported destination kind {destination.kind!r}."
    )


def _bottle_state(
    connection: Connection,
    bottle_id: str,
    *,
    for_update: bool = False,
) -> BottleState:
    statement = """
        SELECT
            b.bottle_id,
            b.sub_location_id,
            b.location_type,
            b.status,
            b.import_batch_id,
            b.import_row_number,
            s.kind AS current_kind
        FROM bottles b
        JOIN sub_locations s ON s.id = b.sub_location_id
        WHERE b.bottle_id = :bottle_id
    """
    if for_update:
        statement += " FOR UPDATE"
    row = connection.execute(
        text(statement),
        {"bottle_id": bottle_id},
    ).mappings().first()
    if row is None:
        raise LocationReconciliationError(
            f"Bottle {bottle_id!r} does not exist in CIMS."
        )
    return BottleState(
        bottle_id=str(row["bottle_id"]),
        sub_location_id=int(row["sub_location_id"]),
        location_type=(
            str(row["location_type"])
            if row["location_type"] is not None
            else None
        ),
        status=str(row["status"]),
        current_kind=str(row["current_kind"]),
        import_batch_id=(
            int(row["import_batch_id"])
            if row["import_batch_id"] is not None
            else None
        ),
        import_row_number=(
            int(row["import_row_number"])
            if row["import_row_number"] is not None
            else None
        ),
    )


def _move_mode(
    move: LocationMove,
    bottle: BottleState,
    destination: DestinationState,
) -> bool:
    if destination.destination.kind == "USER":
        return False
    if bottle.location_type is not None:
        if bottle.location_type not in destination.accepted_location_types:
            raise LocationReconciliationError(
                f"Bottle {move.bottle_id!r} has location type "
                f"{bottle.location_type!r}, which is not accepted at "
                f"{destination.destination.display}."
            )
        return False
    if move.target_row.location_type is not None:
        if (
            move.target_row.location_type
            not in destination.accepted_location_types
        ):
            raise LocationReconciliationError(
                f"Source location type {move.target_row.location_type!r} "
                f"is not accepted at {destination.destination.display}."
            )
        return False
    if len(destination.accepted_location_types) == 1:
        return False
    if bottle.import_batch_id is None or bottle.import_row_number is None:
        raise LocationReconciliationError(
            f"Unclassified bottle {move.bottle_id!r} has no import link and "
            "cannot use the source-import NULL-type exception."
        )
    return True


def _prepare_destinations(
    connection: Connection,
    destinations: dict[SourceDestination, DestinationState],
    created_locations: list[dict[str, object]],
    activated_locations: list[dict[str, object]],
) -> dict[SourceDestination, int]:
    destination_ids = {}
    for destination, state in destinations.items():
        sub_location_id = state.sub_location_id
        if sub_location_id is None:
            if state.storage_definition is None:
                raise LocationReconciliationError(
                    f"Cannot create {destination.display}."
                )
            definition = state.storage_definition
            parent_id = connection.execute(
                text(
                    """
                    SELECT id
                    FROM locations
                    WHERE kind = 'ROOM'
                      AND source_room_id = :room_id
                      AND is_active = 1
                    """
                ),
                {"room_id": definition.room_id},
            ).scalar_one_or_none()
            if parent_id is None:
                raise LocationReconciliationError(
                    f"Parent room {definition.room_id} for "
                    f"{destination.display} is missing or inactive."
                )
            result = connection.execute(
                text(
                    """
                    INSERT INTO sub_locations (
                        location_id,
                        name,
                        kind,
                        source_storage_id,
                        barcode,
                        is_active
                    ) VALUES (
                        :location_id,
                        :name,
                        'STORAGE',
                        :source_storage_id,
                        :barcode,
                        1
                    )
                    """
                ),
                {
                    "location_id": int(parent_id),
                    "name": definition.name,
                    "source_storage_id": int(destination.source_id),
                    "barcode": definition.barcode,
                },
            )
            sub_location_id = int(result.lastrowid)
            created_locations.append(
                {
                    "sub_location_id": sub_location_id,
                    "source_storage_id": int(destination.source_id),
                    "name": definition.name,
                }
            )
        elif not state.active:
            if state.storage_definition is None:
                raise LocationReconciliationError(
                    f"Cannot reactivate {destination.display}."
                )
            definition = state.storage_definition
            connection.execute(
                text(
                    """
                    UPDATE sub_locations
                    SET name = :name,
                        barcode = :barcode,
                        is_active = 1
                    WHERE id = :sub_location_id
                    """
                ),
                {
                    "sub_location_id": sub_location_id,
                    "name": definition.name,
                    "barcode": definition.barcode,
                },
            )
            activated_locations.append(
                {
                    "sub_location_id": sub_location_id,
                    "source_storage_id": int(destination.source_id),
                    "name": definition.name,
                }
            )

        if state.storage_definition is not None:
            _ensure_accepted_types(
                connection,
                sub_location_id,
                state.storage_definition.accepted_location_types,
            )
        destination_ids[destination] = sub_location_id
    return destination_ids


def _ensure_accepted_types(
    connection: Connection,
    sub_location_id: int,
    location_types: Sequence[str],
) -> None:
    existing = {
        str(value[0])
        for value in connection.execute(
            text(
                """
                SELECT location_type
                FROM sub_location_location_types
                WHERE sub_location_id = :sub_location_id
                """
            ),
            {"sub_location_id": sub_location_id},
        )
    }
    for location_type in location_types:
        if location_type in existing:
            continue
        connection.execute(
            text(
                """
                INSERT INTO sub_location_location_types (
                    sub_location_id,
                    location_type
                ) VALUES (
                    :sub_location_id,
                    :location_type
                )
                """
            ),
            {
                "sub_location_id": sub_location_id,
                "location_type": location_type,
            },
        )


def _move_unclassified_bottle(
    connection: Connection,
    bottle: BottleState,
    destination_id: int,
    source_file: str,
) -> tuple[str, str]:
    previous_status = bottle.status
    new_status = (
        previous_status
        if previous_status in {"DISCARDED", "MISSING"}
        else "AVAILABLE"
    )
    event_type = "CHECKED_IN" if bottle.current_kind == "USER" else "MOVED"
    note = (
        f"Reconciled location from {source_file}; "
        "the bottle remains unclassified because the target accepts "
        "multiple location types."
    )
    connection.execute(text("SET @cims_source_location_sync = 1"))
    try:
        connection.execute(
            text(
                """
                UPDATE bottles
                SET
                    sub_location_id = :destination_id,
                    status = :new_status
                WHERE bottle_id = :bottle_id
                """
            ),
            {
                "bottle_id": bottle.bottle_id,
                "destination_id": destination_id,
                "new_status": new_status,
            },
        )
        connection.execute(
            text(
                """
                INSERT INTO bottle_events (
                    bottle_id,
                    event_type,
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
                    :from_id,
                    :to_id,
                    :previous_status,
                    :new_status,
                    NULL,
                    NULL,
                    :note
                )
                """
            ),
            {
                "bottle_id": bottle.bottle_id,
                "event_type": event_type,
                "from_id": bottle.sub_location_id,
                "to_id": destination_id,
                "previous_status": previous_status,
                "new_status": new_status,
                "note": note,
            },
        )
    finally:
        connection.execute(text("SET @cims_source_location_sync = 0"))
    return event_type, new_status


def _annotate_latest_move_event(
    connection: Connection,
    *,
    bottle_id: str,
    destination_id: int,
    source_file: str,
) -> str:
    event = connection.execute(
        text(
            """
            SELECT id, event_type
            FROM bottle_events
            WHERE bottle_id = :bottle_id
              AND to_sub_location_id = :destination_id
            ORDER BY id DESC
            LIMIT 1
            FOR UPDATE
            """
        ),
        {
            "bottle_id": bottle_id,
            "destination_id": destination_id,
        },
    ).mappings().first()
    if event is None:
        raise LocationReconciliationError(
            f"No audit event was created for bottle {bottle_id!r}."
        )
    connection.execute(
        text(
            """
            UPDATE bottle_events
            SET note = CASE
                WHEN note IS NULL OR note = '' THEN :note
                ELSE CONCAT(note, ' ', :note)
            END
            WHERE id = :event_id
            """
        ),
        {
            "event_id": int(event["id"]),
            "note": f"Reconciled location from {source_file}.",
        },
    )
    return str(event["event_type"])


def _report(
    previous: ParsedInventory,
    current: ParsedInventory,
    delta: LocationDelta,
    plan: ReconciliationPlan,
    *,
    committed: bool,
) -> dict[str, object]:
    transitions = Counter(
        (move.previous.kind, move.target.kind)
        for move in delta.moves
    )
    destination_additions = [
        {
            "destination": destination.display,
            "name": (
                state.storage_definition.name
                if state.storage_definition is not None
                else None
            ),
        }
        for destination, state in sorted(
            plan.destinations.items(),
            key=lambda item: (item[0].kind, str(item[0].source_id)),
        )
        if state.sub_location_id is None
    ]
    return {
        "previous_source": str(previous.source_path),
        "previous_sha256": previous.file_sha256,
        "source": str(current.source_path),
        "sha256": current.file_sha256,
        "committed": committed,
        "source_location_changes": len(delta.moves),
        "pending_moves": len(plan.pending_moves),
        "already_at_target": len(plan.already_at_target),
        "unclassified_moves": sum(
            planned.unresolved_location_type
            for planned in plan.pending_moves
        ),
        "storage_locations_to_create": destination_additions,
        "transition_counts": {
            f"{previous_kind}->{target_kind}": count
            for (previous_kind, target_kind), count in sorted(
                transitions.items()
            )
        },
        "source_added_bottles": list(delta.added_bottle_ids),
        "pending_bottle_additions": len(plan.pending_additions),
        "already_present_new_bottles": list(plan.existing_additions),
        "imported_new_bottles": [],
        "new_bottle_import_batch_id": plan.current_batch_id,
        "removed_bottles_not_reconciled": list(delta.removed_bottle_ids),
        "moves": [
            {
                "bottle_id": move.bottle_id,
                "previous": move.previous.display,
                "target": move.target.display,
            }
            for move in delta.moves
        ],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cims-location-reconcile",
        description=(
            "Compare two inventory snapshots and reconcile bottle locations "
            "and newly added bottles without replacing the database."
        ),
    )
    parser.add_argument(
        "previous_source",
        nargs="?",
        type=Path,
        default=DEFAULT_PREVIOUS_INVENTORY,
        help=f"Previously imported CSV (default: {DEFAULT_PREVIOUS_INVENTORY}).",
    )
    parser.add_argument(
        "source",
        nargs="?",
        type=Path,
        default=DEFAULT_INVENTORY,
        help=f"Current CSV (default: {DEFAULT_INVENTORY}).",
    )
    parser.add_argument(
        "--users-file",
        type=Path,
        default=Path("import/CIMS_users.txt"),
        help="Semicolon-separated CIMS user list.",
    )
    parser.add_argument(
        "--commit",
        action="store_true",
        help="Write the reconciliation; otherwise inspect only.",
    )
    parser.add_argument(
        "--database-url",
        help="SQLAlchemy MySQL URL.",
    )
    parser.add_argument(
        "--mysql-login-path",
        help="MySQL client login path, for example 'cims'.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the report as JSON.",
    )
    parser.add_argument(
        "--report",
        type=Path,
        help="Write the complete JSON report to this path.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        previous = parse_inventory(args.previous_source, args.users_file)
        current = parse_inventory(args.source, args.users_file)
        if previous.has_errors or current.has_errors:
            issues = previous.issues + current.issues
            raise SourceValidationError(
                "Inventory location reconciliation requires error-free "
                "source snapshots.",
                tuple(issue for issue in issues if issue.severity == "ERROR"),
            )
        engine = create_engine(
            database_url(args.database_url, args.mysql_login_path),
            pool_pre_ping=True,
        )
        try:
            report = reconcile_locations(
                engine,
                previous=previous,
                current=current,
                commit=args.commit,
            )
        finally:
            engine.dispose()
        _emit_report(args, report)
        return 0
    except (
        DatabaseConfigurationError,
        ImportDatabaseError,
        LocationReconciliationError,
        SourceValidationError,
    ) as exc:
        error_report = {
            "committed": False,
            "error": str(exc),
        }
        _write_report(args.report, error_report)
        if args.json:
            print(json.dumps(error_report, ensure_ascii=False, indent=2))
        else:
            print(f"Location reconciliation failed: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        error_report = {
            "committed": False,
            "error": str(exc),
        }
        _write_report(args.report, error_report)
        if args.json:
            print(json.dumps(error_report, ensure_ascii=False, indent=2))
        else:
            print(f"Database error: {exc}", file=sys.stderr)
        return 1


def _emit_report(
    args: argparse.Namespace,
    report: dict[str, object],
) -> None:
    _write_report(args.report, report)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    mode = "Committed" if report["committed"] else "Dry run"
    print(f"{mode} location reconciliation")
    print(f"Previous: {report['previous_source']}")
    print(f"Current: {report['source']}")
    print(f"Source location changes: {report['source_location_changes']:,}")
    print(f"Pending database moves: {report['pending_moves']:,}")
    print(f"Already at target: {report['already_at_target']:,}")
    print(
        "Transitions: "
        + ", ".join(
            f"{name}={count}"
            for name, count in report["transition_counts"].items()
        )
    )
    print(
        "Storage locations to create: "
        f"{len(report['storage_locations_to_create']):,}"
    )
    print(f"Unclassified moves: {report['unclassified_moves']:,}")
    print(
        "Source-added bottles: "
        f"{len(report['source_added_bottles']):,}"
    )
    print(
        "Pending database bottle additions: "
        f"{report['pending_bottle_additions']:,}"
    )
    print(
        "New bottles already present: "
        f"{len(report['already_present_new_bottles']):,}"
    )
    print(
        "New bottles imported now: "
        f"{len(report['imported_new_bottles']):,}"
    )
    print(
        "Removed bottles intentionally not reconciled: "
        f"{len(report['removed_bottles_not_reconciled']):,}"
    )
    if not report["committed"]:
        print("Dry run only; no database changes were made.")
        print(
            "Re-run with --commit to apply the audited moves and add new "
            "bottles."
        )


def _write_report(path: Path | None, report: dict[str, object]) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _barcode_sort_key(barcode: str) -> tuple[int, int | str]:
    return (0, int(barcode)) if barcode.isdigit() else (1, barcode)


if __name__ == "__main__":
    raise SystemExit(main())

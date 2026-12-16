from __future__ import annotations

import importlib.util
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from backend.importer.location_reconcile import (
    _addition_inventory,
    build_location_delta,
)
from backend.importer.source import parse_inventory


REPOSITORY_ROOT = Path(__file__).parents[2]
PREVIOUS_SOURCE = (
    REPOSITORY_ROOT
    / "import/CBCS-YEARINVENTORY_2026-12-03-123400_2026.csv"
)
CURRENT_SOURCE = (
    REPOSITORY_ROOT
    / "import/CBCS-YEARINVENTORY_2026-12-16_2026.csv"
)
MIGRATION_PATH = (
    REPOSITORY_ROOT
    / "alembic/versions/20261216_0008_source_location_sync.py"
)


def test_december_snapshot_location_delta() -> None:
    previous = parse_inventory(PREVIOUS_SOURCE)
    current = parse_inventory(CURRENT_SOURCE)

    delta = build_location_delta(previous, current)

    assert len(delta.moves) == 72
    assert len(delta.added_bottle_ids) == 17
    assert len(delta.added_rows) == 17
    assert {
        str(row.bottle_id)
        for row in delta.added_rows
    } == set(delta.added_bottle_ids)
    assert delta.removed_bottle_ids == ()
    assert Counter(
        (move.previous.kind, move.target.kind)
        for move in delta.moves
    ) == {
        ("STORAGE", "STORAGE"): 24,
        ("USER", "STORAGE"): 38,
        ("STORAGE", "USER"): 10,
    }


def test_location_delta_keeps_unclassified_bottle_move() -> None:
    previous = parse_inventory(PREVIOUS_SOURCE)
    current = parse_inventory(CURRENT_SOURCE)

    delta = build_location_delta(previous, current)
    move = next(
        move
        for move in delta.moves
        if move.bottle_id == "27731"
    )

    assert move.previous.display == "STORAGE:8681"
    assert move.target.display == "STORAGE:21590"
    assert move.target_row.location_type is None


def test_added_bottle_import_is_limited_to_delta_dependencies() -> None:
    previous = parse_inventory(PREVIOUS_SOURCE)
    current = parse_inventory(CURRENT_SOURCE)
    delta = build_location_delta(previous, current)

    addition = _addition_inventory(current, delta.added_rows)

    assert addition.source_path == current.source_path
    assert addition.file_sha256 == current.file_sha256
    assert len(addition.rows) == 17
    assert {
        definition.code
        for definition in addition.users.definitions
    } == {"r1704", "r6099"}
    assert {
        row.row_number
        for row in addition.rows
    } == set(range(23034, 23051))
    assert addition.has_errors is False


def _load_location_sync_migration():
    spec = importlib.util.spec_from_file_location(
        "source_location_sync",
        MIGRATION_PATH,
    )
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def test_location_sync_migration_creates_before_dropping_old_trigger(
    monkeypatch,
) -> None:
    migration = _load_location_sync_migration()
    statements: list[str] = []
    monkeypatch.setattr(migration, "_trigger_exists", lambda _: False)
    monkeypatch.setattr(
        migration,
        "op",
        SimpleNamespace(execute=lambda statement: statements.append(str(statement))),
    )

    migration.upgrade()

    assert "trg_bottles_placement_before_update_source_sync" in statements[0]
    assert statements[-1].endswith("trg_bottles_placement_before_update")


def test_location_sync_migration_reuses_partial_upgrade(monkeypatch) -> None:
    migration = _load_location_sync_migration()
    statements: list[str] = []
    monkeypatch.setattr(migration, "_trigger_exists", lambda name: name.endswith("source_sync"))
    monkeypatch.setattr(
        migration,
        "op",
        SimpleNamespace(execute=lambda statement: statements.append(str(statement))),
    )

    migration.upgrade()

    assert statements == [
        "DROP TRIGGER IF EXISTS trg_bottles_placement_before_update"
    ]

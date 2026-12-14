from __future__ import annotations

import importlib.util
from pathlib import Path

from sqlalchemy.dialects.mysql import dialect
from sqlalchemy.schema import CreateTable

from backend.models import Base


EXPECTED_TABLES = {
    "bottle_events",
    "bottles",
    "compound",
    "compound_structures",
    "departments",
    "import_batches",
    "import_staging_rows",
    "inventory_registrations",
    "location_types",
    "locations",
    "sub_location_location_types",
    "sub_locations",
    "suppliers",
    "users",
}


def test_metadata_matches_phase1_table_contract() -> None:
    assert set(Base.metadata.tables) == EXPECTED_TABLES
    assert Base.metadata.tables["bottles"].c.location_type.nullable is True
    assert Base.metadata.tables["compound"].c.molecular_formula.nullable
    assert Base.metadata.tables["compound"].c.monoisotopic_mass.nullable
    assert "chk_bottles_short_id" in {
        constraint.name
        for constraint in Base.metadata.tables[
            "bottles"
        ].constraints
    }
    assert (
        "sub_location_id",
        "location_type",
    ) == tuple(
        column.name
        for column in Base.metadata.tables[
            "sub_location_location_types"
        ].primary_key.columns
    )


def test_all_tables_compile_for_mysql() -> None:
    mysql = dialect()
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=mysql))
        assert f"CREATE TABLE {table.name}" in ddl


def test_baseline_contains_all_defensive_triggers() -> None:
    path = (
        Path(__file__).parents[2]
        / "alembic/versions/20261208_0001_phase1_baseline.py"
    )
    spec = importlib.util.spec_from_file_location(
        "phase1_baseline", path
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert len(module.TRIGGERS) == 6
    assert all("TRIGGER trg_" in trigger for trigger in module.TRIGGERS)
    assert all(
        "DEFINER = 'cims_user'@'localhost'" in trigger
        for trigger in module.TRIGGERS
    )

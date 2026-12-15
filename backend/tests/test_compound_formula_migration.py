from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import create_engine, text


MIGRATION_PATH = (
    Path(__file__).parents[2]
    / "alembic/versions/20261215_0004_backfill_compound_formulas.py"
)


def test_formula_migration_backfills_all_parseable_smiles(
    monkeypatch,
) -> None:
    spec = importlib.util.spec_from_file_location(
        "backfill_compound_formulas",
        MIGRATION_PATH,
    )
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    engine = create_engine("sqlite+pysqlite://")
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE compound (
                    cims_id INTEGER PRIMARY KEY,
                    molecular_formula VARCHAR(128)
                )
                """
            )
        )
        connection.execute(
            text(
                """
                CREATE TABLE compound_structures (
                    cims_id INTEGER PRIMARY KEY,
                    canonical_smiles TEXT,
                    source_smiles TEXT
                )
                """
            )
        )
        connection.execute(
            text(
                """
                INSERT INTO compound (cims_id, molecular_formula)
                VALUES
                    (1, NULL),
                    (2, NULL),
                    (3, 'STALE'),
                    (4, 'UNCHANGED')
                """
            )
        )
        connection.execute(
            text(
                """
                INSERT INTO compound_structures (
                    cims_id,
                    canonical_smiles,
                    source_smiles
                )
                VALUES
                    (1, 'CCO', 'OCC'),
                    (2, '[invalid', 'NCC'),
                    (3, '[invalid', '[also-invalid'),
                    (4, NULL, NULL)
                """
            )
        )
        monkeypatch.setattr(
            migration,
            "op",
            SimpleNamespace(get_bind=lambda: connection),
        )

        migration.upgrade()

        formulas = dict(
            connection.execute(
                text(
                    """
                    SELECT cims_id, molecular_formula
                      FROM compound
                     ORDER BY cims_id
                    """
                )
            ).all()
        )

    assert formulas == {
        1: "C2H6O",
        2: "C2H7N",
        3: None,
        4: "UNCHANGED",
    }

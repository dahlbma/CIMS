from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, text


MIGRATION_PATH = (
    Path(__file__).parents[2]
    / "alembic/versions/20261215_0005_backfill_compound_monoisotopic_mass.py"
)


def test_mass_migration_backfills_all_parseable_smiles(
    monkeypatch,
) -> None:
    spec = importlib.util.spec_from_file_location(
        "backfill_compound_monoisotopic_mass",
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
                    monoisotopic_mass NUMERIC(18, 9)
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
                INSERT INTO compound (cims_id, monoisotopic_mass)
                VALUES
                    (1, NULL),
                    (2, NULL),
                    (3, 1),
                    (4, 2)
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

        masses = dict(
            connection.execute(
                text(
                    """
                    SELECT cims_id, monoisotopic_mass
                      FROM compound
                     ORDER BY cims_id
                    """
                )
            ).all()
        )

    assert masses[1] == pytest.approx(46.041864812)
    assert masses[2] == pytest.approx(45.057849224)
    assert masses[3] is None
    assert masses[4] == 2

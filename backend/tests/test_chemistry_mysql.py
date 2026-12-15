from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import create_engine, text

from backend.chemistry.mysql import ChemistryImporter


def test_compound_formula_tracks_imported_structure() -> None:
    engine = create_engine("sqlite+pysqlite://")
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE compound (
                    cims_id INTEGER PRIMARY KEY,
                    molecular_formula VARCHAR(128),
                    molecular_weight NUMERIC(18, 6),
                    monoisotopic_mass NUMERIC(18, 9),
                    ec_number VARCHAR(64)
                )
                """
            )
        )
        connection.execute(
            text(
                """
                INSERT INTO compound (
                    cims_id,
                    molecular_formula,
                    molecular_weight,
                    monoisotopic_mass,
                    ec_number
                ) VALUES (1, 'STALE', NULL, 1, NULL)
                """
            )
        )
        importer = ChemistryImporter(engine)
        importer._upsert_compound(
            connection,
            SimpleNamespace(
                cims_id=1,
                molecular_formula="C2H6O",
                molecular_weight=None,
                monoisotopic_mass=Decimal("46.041864812"),
                ec_number=None,
            ),
        )
        assert connection.execute(
            text(
                """
                SELECT molecular_formula, monoisotopic_mass
                  FROM compound
                 WHERE cims_id = 1
                """
            )
        ).one() == ("C2H6O", 46.041864812)

        importer._upsert_compound(
            connection,
            SimpleNamespace(
                cims_id=1,
                molecular_formula=None,
                molecular_weight=None,
                monoisotopic_mass=None,
                ec_number=None,
            ),
        )
        assert connection.execute(
            text(
                """
                SELECT molecular_formula, monoisotopic_mass
                  FROM compound
                 WHERE cims_id = 1
                """
            )
        ).one() == (None, None)

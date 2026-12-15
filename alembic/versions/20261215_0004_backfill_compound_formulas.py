"""Backfill molecular formulas from stored compound structures.

Revision ID: 20261215_0004
Revises: 20261214_0003
Create Date: 2026-12-15 07:45:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

from backend.chemistry.source import parse_structure_smiles


revision: str = "20261215_0004"
down_revision: str | None = "20261214_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BATCH_SIZE = 1_000


def upgrade() -> None:
    connection = op.get_bind()
    structures = list(
        connection.execute(
            sa.text(
                """
                SELECT cims_id, canonical_smiles, source_smiles
                  FROM compound_structures
                 WHERE canonical_smiles IS NOT NULL
                    OR source_smiles IS NOT NULL
                 ORDER BY cims_id
                """
            )
        ).mappings()
    )
    updates = [
        {
            "cims_id": int(row["cims_id"]),
            "molecular_formula": _molecular_formula(
                row["canonical_smiles"],
                row["source_smiles"],
            ),
        }
        for row in structures
    ]
    statement = sa.text(
        """
        UPDATE compound
           SET molecular_formula = :molecular_formula
         WHERE cims_id = :cims_id
        """
    )
    for offset in range(0, len(updates), BATCH_SIZE):
        connection.execute(statement, updates[offset : offset + BATCH_SIZE])


def downgrade() -> None:
    # The values that predated this data migration cannot be reconstructed.
    pass


def _molecular_formula(
    canonical_smiles: object,
    source_smiles: object,
) -> str | None:
    for smiles in (canonical_smiles, source_smiles):
        if smiles is None:
            continue
        parsed = parse_structure_smiles(str(smiles))
        if parsed.parse_status == "VALID":
            return parsed.molecular_formula
    return None

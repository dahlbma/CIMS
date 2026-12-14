"""Add RDKit-derived compound properties.

Revision ID: 20261214_0003
Revises: 20261214_0002
Create Date: 2026-12-14 09:30:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261214_0003"
down_revision: str | None = "20261214_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "compound",
        sa.Column("molecular_formula", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "compound",
        sa.Column(
            "monoisotopic_mass",
            sa.Numeric(precision=18, scale=9),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("compound", "monoisotopic_mass")
    op.drop_column("compound", "molecular_formula")

"""Add the CIMS superuser account.

Revision ID: 20261215_0006
Revises: 20261215_0005
Create Date: 2026-12-15 11:02:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261215_0006"
down_revision: str | None = "20261215_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    connection = op.get_bind()
    existing = connection.execute(
        sa.text(
            """
            SELECT user_code
              FROM users
             WHERE user_code = 'super'
            """
        )
    ).scalar_one_or_none()
    if existing is None:
        connection.execute(
            sa.text(
                """
                INSERT INTO users (
                    user_code,
                    display_name,
                    is_active
                ) VALUES (
                    'super',
                    'CIMS Superuser',
                    1
                )
                """
            )
        )
        return
    connection.execute(
        sa.text(
            """
            UPDATE users
               SET display_name = 'CIMS Superuser',
                   is_active = 1
             WHERE user_code = 'super'
            """
        )
    )


def downgrade() -> None:
    # Keep the account and any subsequent user changes on downgrade.
    pass

"""Add personal locations for active users that lack one.

Revision ID: 20261215_0007
Revises: 20261215_0006
Create Date: 2026-12-15 11:31:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261215_0007"
down_revision: str | None = "20261215_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    connection = op.get_bind()
    hub_ids = list(
        connection.execute(
            sa.text(
                """
                SELECT id
                  FROM locations
                 WHERE kind = 'USER_HUB'
                   AND is_active = 1
                """
            )
        ).scalars()
    )
    if len(hub_ids) != 1:
        raise RuntimeError(
            "Expected exactly one active USER_HUB location before "
            "creating personal user locations."
        )
    connection.execute(
        sa.text(
            """
            INSERT INTO sub_locations (
                location_id,
                name,
                kind,
                barcode,
                user_code,
                is_active
            )
            SELECT
                :location_id,
                u.display_name,
                'USER',
                u.user_code,
                u.user_code,
                1
              FROM users AS u
             WHERE u.is_active = 1
               AND NOT EXISTS (
                   SELECT 1
                     FROM sub_locations AS s
                    WHERE s.kind = 'USER'
                      AND s.user_code = u.user_code
               )
            """
        ),
        {"location_id": int(hub_ids[0])},
    )


def downgrade() -> None:
    # Retain user locations and any bottles later assigned to them.
    pass

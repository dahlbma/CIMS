"""Use short label-friendly IDs for generated bottles.

Revision ID: 20261214_0002
Revises: 20261208_0001
Create Date: 2026-12-14 08:50:00
"""
from __future__ import annotations

from collections.abc import Sequence
import re

from alembic import op
import sqlalchemy as sa


revision: str = "20261214_0002"
down_revision: str | None = "20261208_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHECK_NAME = "chk_bottles_short_id"
MIGRATION_NOTE_PREFIX = "Shortened generated bottle barcode "


def upgrade() -> None:
    connection = op.get_bind()
    compact_ids = connection.execute(
        sa.text("SELECT bottle_id FROM bottles")
    ).scalars()
    used_numbers = {
        int(bottle_id[1:])
        for bottle_id in compact_ids
        if len(bottle_id) == 6
        and bottle_id.startswith("B")
        and bottle_id[1:].isdigit()
    }
    start = (max(used_numbers) + 1) if used_numbers else 1
    generated_rows = list(
        connection.execute(
            sa.text(
                """
                SELECT bottle_id
                  FROM bottles
                 WHERE bottle_id LIKE 'CIMS-%'
                 ORDER BY created_at, bottle_id
                """
            )
        ).mappings()
    )

    for row in generated_rows:
        old_bottle_id = str(row["bottle_id"])
        actor_user_code = connection.execute(
            sa.text(
                """
                SELECT actor_user_code
                  FROM bottle_events
                 WHERE bottle_id = :bottle_id
                 ORDER BY id
                 LIMIT 1
                """
            ),
            {"bottle_id": old_bottle_id},
        ).scalar_one_or_none()
        number = _next_number(used_numbers, start)
        used_numbers.add(number)
        new_bottle_id = f"B{number:05d}"
        connection.execute(
            sa.text(
                """
                UPDATE bottles
                   SET bottle_id = :new_bottle_id
                 WHERE bottle_id = :old_bottle_id
                """
            ),
            {
                "old_bottle_id": old_bottle_id,
                "new_bottle_id": new_bottle_id,
            },
        )
        connection.execute(
            sa.text(
                """
                INSERT INTO bottle_events (
                    bottle_id,
                    event_type,
                    actor_user_code,
                    note
                )
                VALUES (
                    :bottle_id,
                    'BARCODE_REPLACED',
                    :actor_user_code,
                    :note
                )
                """
            ),
            {
                "bottle_id": new_bottle_id,
                "actor_user_code": actor_user_code,
                "note": (
                    f"{MIGRATION_NOTE_PREFIX}{old_bottle_id} "
                    f"to {new_bottle_id}."
                ),
            },
        )
        start = number + 1

    inspector = sa.inspect(connection)
    check_names = {
        constraint.get("name")
        for constraint in inspector.get_check_constraints("bottles")
    }
    if CHECK_NAME not in check_names:
        if connection.dialect.name == "sqlite":
            with op.batch_alter_table("bottles") as batch_op:
                batch_op.create_check_constraint(
                    CHECK_NAME,
                    "length(bottle_id) <= 6",
                )
        else:
            op.create_check_constraint(
                CHECK_NAME,
                "bottles",
                "length(bottle_id) <= 6",
            )


def downgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    check_names = {
        constraint.get("name")
        for constraint in inspector.get_check_constraints("bottles")
    }
    if CHECK_NAME in check_names:
        if connection.dialect.name == "sqlite":
            with op.batch_alter_table("bottles") as batch_op:
                batch_op.drop_constraint(CHECK_NAME, type_="check")
        else:
            op.drop_constraint(CHECK_NAME, "bottles", type_="check")

    events = connection.execute(
        sa.text(
            """
            SELECT id, bottle_id, note
              FROM bottle_events
             WHERE event_type = 'BARCODE_REPLACED'
               AND note LIKE :prefix
             ORDER BY id DESC
            """
        ),
        {"prefix": f"{MIGRATION_NOTE_PREFIX}%"},
    ).mappings()
    pattern = re.compile(
        rf"^{re.escape(MIGRATION_NOTE_PREFIX)}(.+) to (B\d{{5}})\.$"
    )
    for event in events:
        match = pattern.match(str(event["note"]))
        if match is None:
            continue
        old_bottle_id, new_bottle_id = match.groups()
        if str(event["bottle_id"]) != new_bottle_id:
            continue
        connection.execute(
            sa.text(
                """
                UPDATE bottles
                   SET bottle_id = :old_bottle_id
                 WHERE bottle_id = :new_bottle_id
                """
            ),
            {
                "old_bottle_id": old_bottle_id,
                "new_bottle_id": new_bottle_id,
            },
        )
        connection.execute(
            sa.text("DELETE FROM bottle_events WHERE id = :event_id"),
            {"event_id": event["id"]},
        )


def _next_number(used_numbers: set[int], start: int) -> int:
    for number in range(start, 100_000):
        if number not in used_numbers:
            return number
    for number in range(1, start):
        if number not in used_numbers:
            return number
    raise RuntimeError("No unused short bottle IDs remain.")

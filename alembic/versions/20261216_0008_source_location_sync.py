"""Allow audited source reconciliation of unclassified bottle moves.

Revision ID: 20261216_0008
Revises: 20261215_0007
Create Date: 2026-12-16 13:30:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text


revision: str = "20261216_0008"
down_revision: str | None = "20261215_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


OLD_TRIGGER = """
CREATE DEFINER = 'cims_user'@'localhost'
TRIGGER trg_bottles_placement_before_update
BEFORE UPDATE ON bottles
FOR EACH ROW
BEGIN
    DECLARE destination_kind VARCHAR(16);
    DECLARE accepted_type_count INT;
    DECLARE sole_accepted_type VARCHAR(48);

    SELECT kind
      INTO destination_kind
      FROM sub_locations
     WHERE id = NEW.sub_location_id;

    IF destination_kind IS NOT NULL
       AND destination_kind <> 'USER'
       AND NEW.sub_location_id <> OLD.sub_location_id
       AND NEW.location_type IS NULL THEN
        SELECT COUNT(*), MAX(location_type)
          INTO accepted_type_count, sole_accepted_type
          FROM sub_location_location_types
         WHERE sub_location_id = NEW.sub_location_id;

        IF accepted_type_count = 1 THEN
            SET NEW.location_type = sole_accepted_type;
        ELSE
            SIGNAL SQLSTATE '45000'
              SET MESSAGE_TEXT = 'An unclassified bottle requires a single-type physical destination or explicit classification';
        END IF;
    END IF;

    IF destination_kind IS NOT NULL
       AND destination_kind <> 'USER'
       AND NEW.location_type IS NULL
       AND (
         NEW.sub_location_id <> OLD.sub_location_id
         OR OLD.location_type IS NOT NULL
       ) THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'A classified bottle cannot become unclassified at a physical placement';
    ELSEIF destination_kind IS NOT NULL
       AND destination_kind <> 'USER'
       AND NEW.location_type IS NOT NULL
       AND NOT EXISTS (
         SELECT 1
           FROM sub_location_location_types
          WHERE sub_location_id = NEW.sub_location_id
            AND location_type = NEW.location_type
       ) THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'Physical sub-location must accept the bottle location_type';
    END IF;
END
"""

NEW_TRIGGER = """
CREATE DEFINER = 'cims_user'@'localhost'
TRIGGER trg_bottles_placement_before_update_source_sync
BEFORE UPDATE ON bottles
FOR EACH ROW
BEGIN
    DECLARE destination_kind VARCHAR(16);
    DECLARE accepted_type_count INT;
    DECLARE sole_accepted_type VARCHAR(48);

    SELECT kind
      INTO destination_kind
      FROM sub_locations
     WHERE id = NEW.sub_location_id;

    IF destination_kind IS NOT NULL
       AND destination_kind <> 'USER'
       AND NEW.sub_location_id <> OLD.sub_location_id
       AND NEW.location_type IS NULL
       AND NOT (
         COALESCE(@cims_source_location_sync, 0) = 1
         AND NEW.import_batch_id IS NOT NULL
         AND NEW.import_row_number IS NOT NULL
       ) THEN
        SELECT COUNT(*), MAX(location_type)
          INTO accepted_type_count, sole_accepted_type
          FROM sub_location_location_types
         WHERE sub_location_id = NEW.sub_location_id;

        IF accepted_type_count = 1 THEN
            SET NEW.location_type = sole_accepted_type;
        ELSE
            SIGNAL SQLSTATE '45000'
              SET MESSAGE_TEXT = 'An unclassified bottle requires a single-type physical destination or explicit classification';
        END IF;
    END IF;

    IF destination_kind IS NOT NULL
       AND destination_kind <> 'USER'
       AND NEW.location_type IS NULL
       AND (
         NEW.sub_location_id <> OLD.sub_location_id
         OR OLD.location_type IS NOT NULL
       )
       AND NOT (
         COALESCE(@cims_source_location_sync, 0) = 1
         AND NEW.import_batch_id IS NOT NULL
         AND NEW.import_row_number IS NOT NULL
       ) THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'A classified bottle cannot become unclassified at a physical placement';
    ELSEIF destination_kind IS NOT NULL
       AND destination_kind <> 'USER'
       AND NEW.location_type IS NOT NULL
       AND NOT EXISTS (
         SELECT 1
           FROM sub_location_location_types
          WHERE sub_location_id = NEW.sub_location_id
            AND location_type = NEW.location_type
       ) THEN
        SIGNAL SQLSTATE '45000'
          SET MESSAGE_TEXT = 'Physical sub-location must accept the bottle location_type';
    END IF;
END
"""


def upgrade() -> None:
    if not _trigger_exists(
        "trg_bottles_placement_before_update_source_sync"
    ):
        op.execute(text(NEW_TRIGGER))
    op.execute(
        "DROP TRIGGER IF EXISTS trg_bottles_placement_before_update"
    )


def downgrade() -> None:
    if not _trigger_exists("trg_bottles_placement_before_update"):
        op.execute(text(OLD_TRIGGER))
    op.execute(
        "DROP TRIGGER IF EXISTS "
        "trg_bottles_placement_before_update_source_sync"
    )


def _trigger_exists(trigger_name: str) -> bool:
    return bool(
        op.get_bind().execute(
            text(
                """
                SELECT 1
                FROM information_schema.TRIGGERS
                WHERE TRIGGER_SCHEMA = DATABASE()
                  AND TRIGGER_NAME = :trigger_name
                """
            ),
            {"trigger_name": trigger_name},
        ).first()
    )

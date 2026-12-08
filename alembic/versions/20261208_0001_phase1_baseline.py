"""Phase 1 CIMS baseline schema.

Revision ID: 20261208_0001
Revises:
Create Date: 2026-12-08 11:50:00
"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import context, op
from sqlalchemy import select, text

from backend.models import Base


revision: str = "20261208_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


LOCATION_TYPES = (
    ("ORGANIC_COMPOUNDS", "Organic compounds", "Organiska ämnen"),
    (
        "INORGANIC_SUBSTANCES_SALTS",
        "Inorganic substances/Salts",
        "Oorganiska ämnen/Salter",
    ),
    ("HYDRIDES", "Hydrides", "Hydrider"),
    ("FRIDGE", "Fridge", "Kyl"),
    ("FREEZER", "Freezer", "Frys -40"),
    ("ACIDS", "Acids", "Syror"),
    ("PRECURSORS", "Precursors", "Prekursorer"),
    ("CATALYSTS", "Catalysts", "Katalysatorer"),
    ("POISONS", "Poisons", "Gifter"),
    ("GASES", "Gases", "Gaser"),
    ("B_CLASS", "B-class", "A/B-kemikalier"),
    ("BASES", "Bases", "Baser"),
)

TRIGGERS = (
    """
    CREATE DEFINER = 'cims_user'@'localhost'
    TRIGGER trg_bottles_placement_before_insert
    BEFORE INSERT ON bottles
    FOR EACH ROW
    BEGIN
        DECLARE destination_kind VARCHAR(16);

        SELECT kind
          INTO destination_kind
          FROM sub_locations
         WHERE id = NEW.sub_location_id;

        IF destination_kind IS NOT NULL
           AND destination_kind <> 'USER'
           AND NEW.location_type IS NULL
           AND (
             NEW.import_batch_id IS NULL
             OR NEW.import_row_number IS NULL
           ) THEN
            SIGNAL SQLSTATE '45000'
              SET MESSAGE_TEXT = 'A physical placement requires a bottle location_type outside import';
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
    """,
    """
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
    """,
    """
    CREATE DEFINER = 'cims_user'@'localhost'
    TRIGGER trg_sub_location_types_before_insert
    BEFORE INSERT ON sub_location_location_types
    FOR EACH ROW
    BEGIN
        DECLARE destination_kind VARCHAR(16);

        SELECT kind
          INTO destination_kind
          FROM sub_locations
         WHERE id = NEW.sub_location_id;

        IF destination_kind = 'USER' THEN
            SIGNAL SQLSTATE '45000'
              SET MESSAGE_TEXT = 'USER sub-locations must not have restricted location types';
        END IF;
    END
    """,
    """
    CREATE DEFINER = 'cims_user'@'localhost'
    TRIGGER trg_sub_location_types_before_update
    BEFORE UPDATE ON sub_location_location_types
    FOR EACH ROW
    BEGIN
        DECLARE destination_kind VARCHAR(16);

        SELECT kind
          INTO destination_kind
          FROM sub_locations
         WHERE id = NEW.sub_location_id;

        IF destination_kind = 'USER' THEN
            SIGNAL SQLSTATE '45000'
              SET MESSAGE_TEXT = 'USER sub-locations must not have restricted location types';
        ELSEIF EXISTS (
          SELECT 1
            FROM bottles
           WHERE sub_location_id = OLD.sub_location_id
             AND location_type = OLD.location_type
        ) THEN
            SIGNAL SQLSTATE '45000'
              SET MESSAGE_TEXT = 'Cannot replace a location_type used by a bottle at this destination';
        END IF;
    END
    """,
    """
    CREATE DEFINER = 'cims_user'@'localhost'
    TRIGGER trg_sub_location_types_before_delete
    BEFORE DELETE ON sub_location_location_types
    FOR EACH ROW
    BEGIN
        IF EXISTS (
          SELECT 1
            FROM bottles
           WHERE sub_location_id = OLD.sub_location_id
             AND location_type = OLD.location_type
        ) THEN
            SIGNAL SQLSTATE '45000'
              SET MESSAGE_TEXT = 'Cannot remove a location_type used by a bottle at this destination';
        END IF;
    END
    """,
    """
    CREATE DEFINER = 'cims_user'@'localhost'
    TRIGGER trg_sub_locations_placement_before_update
    BEFORE UPDATE ON sub_locations
    FOR EACH ROW
    BEGIN
        IF NEW.kind = 'USER'
           AND EXISTS (
             SELECT 1
               FROM sub_location_location_types
              WHERE sub_location_id = NEW.id
           ) THEN
            SIGNAL SQLSTATE '45000'
              SET MESSAGE_TEXT = 'USER sub-locations must not have restricted location types';
        ELSEIF NEW.kind <> 'USER'
           AND EXISTS (
             SELECT 1
               FROM bottles b
              WHERE b.sub_location_id = NEW.id
                AND b.location_type IS NOT NULL
                AND NOT EXISTS (
                  SELECT 1
                    FROM sub_location_location_types slt
                   WHERE slt.sub_location_id = NEW.id
                     AND slt.location_type = b.location_type
                )
           ) THEN
            SIGNAL SQLSTATE '45000'
              SET MESSAGE_TEXT = 'Physical sub-location must accept every current bottle location_type';
        END IF;
    END
    """,
)


def upgrade() -> None:
    connection = op.get_bind()
    Base.metadata.create_all(connection, checkfirst=True)
    updated_at_tables = (
        "bottles",
        "compound",
        "compound_structures",
        "departments",
        "inventory_registrations",
        "locations",
        "sub_locations",
        "suppliers",
        "users",
    )
    for table_name in updated_at_tables:
        op.execute(
            f"ALTER TABLE {table_name} MODIFY updated_at DATETIME NOT NULL "
            "DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"
        )
    table = Base.metadata.tables["location_types"]
    existing = (
        set(connection.execute(select(table.c.code)).scalars())
        if not context.is_offline_mode()
        else set()
    )
    missing = [
        {
            "code": code,
            "display_name": display_name,
            "source_label_sv": source_label_sv,
            "is_active": True,
        }
        for code, display_name, source_label_sv in LOCATION_TYPES
        if code not in existing
    ]
    if missing:
        op.bulk_insert(table, missing)
    for trigger in TRIGGERS:
        op.execute(text(trigger))


def downgrade() -> None:
    for trigger_name in (
        "trg_sub_locations_placement_before_update",
        "trg_sub_location_types_before_delete",
        "trg_sub_location_types_before_update",
        "trg_sub_location_types_before_insert",
        "trg_bottles_placement_before_update",
        "trg_bottles_placement_before_insert",
    ):
        op.execute(f"DROP TRIGGER IF EXISTS {trigger_name}")
    Base.metadata.drop_all(op.get_bind())

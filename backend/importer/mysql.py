from __future__ import annotations

import json
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Any, Iterable, Mapping, Sequence

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from .contracts import LOCATION_TYPE_VALUES
from .source import (
    InventoryRow,
    ParsedInventory,
    is_personal_user_row,
    is_temporary_user_row,
    physical_destination_key,
    raw_row_json,
    user_code_for_row,
)


REQUIRED_TABLES = frozenset(
    {
        "bottle_events",
        "bottles",
        "compound",
        "departments",
        "import_batches",
        "import_staging_rows",
        "inventory_registrations",
        "location_types",
        "locations",
        "sub_location_location_types",
        "sub_locations",
        "suppliers",
        "users",
    }
)


class ImportDatabaseError(RuntimeError):
    pass


class DuplicateImportBatchError(ImportDatabaseError):
    pass


class MissingSchemaError(ImportDatabaseError):
    pass


class InventoryImporter:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def commit(self, inventory: ParsedInventory) -> int:
        with self.engine.begin() as connection:
            return self.commit_in_transaction(connection, inventory)

    def commit_in_transaction(
        self,
        connection: Connection,
        inventory: ParsedInventory,
    ) -> int:
        if inventory.has_errors:
            raise ImportDatabaseError(
                f"Cannot commit inventory with {inventory.error_count} "
                "validation errors."
            )

        self._verify_schema(connection)
        batch_id = self._insert_batch(connection, inventory)
        self._insert_staging_rows(connection, inventory, batch_id)

        self._upsert_location_types(connection)
        department_ids = self._upsert_departments(connection, inventory)
        supplier_ids = self._upsert_suppliers(connection, inventory)
        self._upsert_users(connection, inventory)

        location_ids, user_hub_ids = self._upsert_locations(
            connection,
            inventory,
            department_ids,
        )
        sub_location_ids = self._upsert_sub_locations(
            connection,
            inventory,
            location_ids,
            user_hub_ids,
        )
        self._upsert_compounds(connection, inventory)
        registration_ids = self._upsert_registrations(
            connection,
            inventory,
            batch_id,
            department_ids,
            sub_location_ids,
        )
        self._upsert_bottles(
            connection,
            inventory,
            batch_id,
            supplier_ids,
            sub_location_ids,
            registration_ids,
        )
        self._insert_bottle_events(
            connection,
            inventory,
            sub_location_ids,
        )
        self._link_staging_rows(
            connection,
            inventory,
            batch_id,
            registration_ids,
        )
        self._complete_batch(connection, inventory, batch_id)
        return batch_id

    def _verify_schema(self, connection: Connection) -> None:
        existing = set(
            connection.execute(
                text(
                    """
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = DATABASE()
                      AND table_type = 'BASE TABLE'
                    """
                )
            ).scalars()
        )
        missing = sorted(REQUIRED_TABLES - existing)
        if missing:
            raise MissingSchemaError(
                "CIMS schema is not initialized; missing tables: "
                + ", ".join(missing)
                + ". Apply design/CIMS_schema.sql before committing."
            )

    def _insert_batch(
        self,
        connection: Connection,
        inventory: ParsedInventory,
    ) -> int:
        existing = connection.execute(
            text(
                """
                SELECT id, status, source_file_name, created_at
                FROM import_batches
                WHERE file_sha256 = :file_sha256
                """
            ),
            {"file_sha256": inventory.file_sha256},
        ).mappings().first()
        if existing:
            raise DuplicateImportBatchError(
                f"{inventory.source_path.name} has already been processed "
                f"as import batch {existing['id']} "
                f"(status={existing['status']})."
            )

        report = inventory.report()
        source_years = sorted(
            {
                int(row.value("Year"))
                for row in inventory.rows
                if row.value("Year")
            }
        )
        result = connection.execute(
            text(
                """
                INSERT INTO import_batches (
                    source_file_name,
                    source_file_type,
                    file_sha256,
                    character_set,
                    delimiter_char,
                    source_year,
                    status,
                    total_rows,
                    valid_rows,
                    warning_rows,
                    error_rows,
                    started_at,
                    summary
                ) VALUES (
                    :source_file_name,
                    'CSV',
                    :file_sha256,
                    'cp1252',
                    ';',
                    :source_year,
                    'VALIDATING',
                    :total_rows,
                    :valid_rows,
                    :warning_rows,
                    :error_rows,
                    CURRENT_TIMESTAMP,
                    CAST(:summary AS JSON)
                )
                """
            ),
            {
                "source_file_name": inventory.source_path.name,
                "file_sha256": inventory.file_sha256,
                "source_year": source_years[0] if len(source_years) == 1 else None,
                "total_rows": report["total_rows"],
                "valid_rows": report["valid_rows"],
                "warning_rows": report["warning_rows"],
                "error_rows": report["error_rows"],
                "summary": json.dumps(
                    report,
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            },
        )
        return int(result.lastrowid)

    def _insert_staging_rows(
        self,
        connection: Connection,
        inventory: ParsedInventory,
        batch_id: int,
    ) -> None:
        parameters = []
        for row in inventory.rows:
            messages = [issue.to_dict() for issue in row.issues]
            if row.has_errors:
                validation_status = "ERROR"
            elif messages:
                validation_status = "WARNING"
            else:
                validation_status = "PENDING"
            parameters.append(
                {
                    "import_batch_id": batch_id,
                    "source_row_number": row.row_number,
                    "source_year": _int(row, "Year"),
                    "source_inventory_id": _int(row, "Inventoryid"),
                    "source_transaction_id": _int(row, "transid"),
                    "source_klara_id": _int(row, "Klaraid"),
                    "source_barcode": row.nullable("Barcode"),
                    "source_storage_barcode": row.nullable(
                        "StorageBarcodeId"
                    ),
                    "source_record_type": row.nullable("transtyp"),
                    "record_kind": row.record_kind,
                    "raw_row": raw_row_json(row),
                    "validation_status": validation_status,
                    "validation_messages": (
                        json.dumps(
                            messages,
                            ensure_ascii=False,
                            separators=(",", ":"),
                        )
                        if messages
                        else None
                    ),
                }
            )
        _execute_many(
            connection,
            """
            INSERT INTO import_staging_rows (
                import_batch_id,
                source_row_number,
                source_year,
                source_inventory_id,
                source_transaction_id,
                source_klara_id,
                source_barcode,
                source_storage_barcode,
                source_record_type,
                record_kind,
                raw_row,
                validation_status,
                validation_messages
            ) VALUES (
                :import_batch_id,
                :source_row_number,
                :source_year,
                :source_inventory_id,
                :source_transaction_id,
                :source_klara_id,
                :source_barcode,
                :source_storage_barcode,
                :source_record_type,
                :record_kind,
                CAST(:raw_row AS JSON),
                :validation_status,
                CAST(:validation_messages AS JSON)
            )
            """,
            parameters,
        )

    def _upsert_location_types(self, connection: Connection) -> None:
        parameters = [
            {
                "code": code,
                "display_name": display_name,
                "source_label_sv": source_label,
            }
            for source_label, (code, display_name) in LOCATION_TYPE_VALUES.items()
        ]
        _execute_many(
            connection,
            """
            INSERT INTO location_types (
                code,
                display_name,
                source_label_sv
            ) VALUES (
                :code,
                :display_name,
                :source_label_sv
            )
            ON DUPLICATE KEY UPDATE
                display_name = VALUES(display_name),
                source_label_sv = VALUES(source_label_sv),
                is_active = 1
            """,
            parameters,
        )

    def _upsert_departments(
        self,
        connection: Connection,
        inventory: ParsedInventory,
    ) -> dict[int, int]:
        records = _unique_by(
            inventory.rows,
            key=lambda row: int(row.value("Orgid")),
            values=lambda row: {
                "source_org_id": int(row.value("Orgid")),
                "name": row.value("Organisation"),
                "business_area": row.nullable("Verksamhet"),
            },
            description="organization",
        )
        _execute_many(
            connection,
            """
            INSERT INTO departments (
                source_org_id,
                name,
                business_area,
                is_active
            ) VALUES (
                :source_org_id,
                :name,
                :business_area,
                1
            )
            ON DUPLICATE KEY UPDATE
                name = VALUES(name),
                business_area = VALUES(business_area),
                is_active = 1
            """,
            list(records.values()),
        )
        return _lookup_by_source_id(
            connection,
            "departments",
            "source_org_id",
            records,
        )

    def _upsert_suppliers(
        self,
        connection: Connection,
        inventory: ParsedInventory,
    ) -> dict[int, int]:
        records = _unique_by(
            inventory.rows,
            key=lambda row: int(row.value("Supplierid")),
            values=lambda row: {
                "source_supplier_id": int(row.value("Supplierid")),
                "name": row.nullable("Supplier"),
            },
            description="supplier",
        )
        _execute_many(
            connection,
            """
            INSERT INTO suppliers (
                source_supplier_id,
                name,
                is_active
            ) VALUES (
                :source_supplier_id,
                :name,
                1
            )
            ON DUPLICATE KEY UPDATE
                name = VALUES(name),
                is_active = 1
            """,
            list(records.values()),
        )
        return _lookup_by_source_id(
            connection,
            "suppliers",
            "source_supplier_id",
            records,
        )

    def _upsert_users(
        self,
        connection: Connection,
        inventory: ParsedInventory,
    ) -> None:
        _execute_many(
            connection,
            """
            INSERT INTO users (
                user_code,
                display_name,
                is_active
            ) VALUES (
                :user_code,
                :display_name,
                1
            )
            ON DUPLICATE KEY UPDATE
                display_name = VALUES(display_name),
                is_active = 1
            """,
            [
                {
                    "user_code": definition.code,
                    "display_name": definition.display_name,
                }
                for definition in inventory.users.definitions
            ],
        )

    def _upsert_locations(
        self,
        connection: Connection,
        inventory: ParsedInventory,
        department_ids: Mapping[int, int],
    ) -> tuple[dict[int, int], dict[int, int]]:
        physical_rows = [
            row
            for row in inventory.rows
            if not is_personal_user_row(row.values)
        ]
        rooms = _unique_by(
            physical_rows,
            key=lambda row: int(row.value("Roomid")),
            values=lambda row: {
                "department_id": department_ids[int(row.value("Orgid"))],
                "source_room_id": int(row.value("Roomid")),
                "source_room_barcode": row.nullable("RoomBarcodeId"),
                "name": row.value("Room"),
                "room_database": (
                    row.value("RoomDB").lower()
                    if row.value("RoomDB")
                    else None
                ),
                "directory_path": row.nullable("mapp"),
                "property_name": row.nullable("fast"),
                "building": row.nullable("building"),
                "floor": row.nullable("floor"),
            },
            description="physical room",
            compare_ignore_fields=frozenset({"room_database"}),
        )
        _execute_many(
            connection,
            """
            INSERT INTO locations (
                department_id,
                source_room_id,
                source_room_barcode,
                name,
                room_database,
                directory_path,
                property_name,
                building,
                floor,
                kind,
                is_active
            ) VALUES (
                :department_id,
                :source_room_id,
                :source_room_barcode,
                :name,
                :room_database,
                :directory_path,
                :property_name,
                :building,
                :floor,
                'ROOM',
                1
            )
            ON DUPLICATE KEY UPDATE
                department_id = VALUES(department_id),
                source_room_barcode = VALUES(source_room_barcode),
                name = VALUES(name),
                room_database = VALUES(room_database),
                directory_path = VALUES(directory_path),
                property_name = VALUES(property_name),
                building = VALUES(building),
                floor = VALUES(floor),
                kind = 'ROOM',
                is_active = 1
            """,
            list(rooms.values()),
        )

        personal_departments = sorted(
            {
                department_ids[int(row.value("Orgid"))]
                for row in inventory.rows
                if is_personal_user_row(row.values)
            }
        )
        if not personal_departments:
            personal_departments = sorted(department_ids.values())
        _execute_many(
            connection,
            """
            INSERT INTO locations (
                department_id,
                name,
                kind,
                is_active
            ) VALUES (
                :department_id,
                'Users CIMS',
                'USER_HUB',
                1
            )
            ON DUPLICATE KEY UPDATE
                kind = 'USER_HUB',
                is_active = 1
            """,
            [
                {"department_id": department_id}
                for department_id in personal_departments
            ],
        )

        room_ids = {
            int(row["source_room_id"]): int(row["id"])
            for row in connection.execute(
                text(
                    """
                    SELECT id, source_room_id
                    FROM locations
                    WHERE kind = 'ROOM' AND source_room_id IS NOT NULL
                    """
                )
            ).mappings()
        }
        user_hub_ids = {
            int(row["department_id"]): int(row["id"])
            for row in connection.execute(
                text(
                    """
                    SELECT id, department_id
                    FROM locations
                    WHERE kind = 'USER_HUB'
                    """
                )
            ).mappings()
        }
        return room_ids, user_hub_ids

    def _upsert_sub_locations(
        self,
        connection: Connection,
        inventory: ParsedInventory,
        location_ids: Mapping[int, int],
        user_hub_ids: Mapping[int, int],
    ) -> dict[str, dict[int | str, int]]:
        room_defaults = _unique_by(
            (
                row
                for row in inventory.rows
                if not is_personal_user_row(row.values)
            ),
            key=lambda row: int(row.value("Roomid")),
            values=lambda row: {
                "location_id": location_ids[int(row.value("Roomid"))],
                "name": row.value("Room"),
                "source_room_id": int(row.value("Roomid")),
            },
            description="room default sub-location",
        )
        _execute_many(
            connection,
            """
            INSERT INTO sub_locations (
                location_id,
                name,
                kind,
                source_room_id,
                is_active
            ) VALUES (
                :location_id,
                :name,
                'ROOM',
                :source_room_id,
                1
            )
            ON DUPLICATE KEY UPDATE
                location_id = VALUES(location_id),
                name = VALUES(name),
                is_active = 1
            """,
            list(room_defaults.values()),
        )

        storage_records = _unique_by(
            (
                row
                for row in inventory.rows
                if row.value("Storageid")
                and not is_temporary_user_row(row.values)
            ),
            key=lambda row: int(row.value("Storageid")),
            values=lambda row: {
                "location_id": location_ids[int(row.value("Roomid"))],
                "name": row.value("Storage"),
                "source_storage_id": int(row.value("Storageid")),
                "barcode": row.nullable("StorageBarcodeId"),
            },
            description="storage sub-location",
        )
        _execute_many(
            connection,
            """
            INSERT INTO sub_locations (
                location_id,
                name,
                kind,
                source_storage_id,
                barcode,
                is_active
            ) VALUES (
                :location_id,
                :name,
                'STORAGE',
                :source_storage_id,
                :barcode,
                1
            )
            ON DUPLICATE KEY UPDATE
                location_id = VALUES(location_id),
                name = VALUES(name),
                barcode = VALUES(barcode),
                is_active = 1
            """,
            list(storage_records.values()),
        )

        default_user_hub = (
            next(iter(user_hub_ids.values()))
            if len(user_hub_ids) == 1
            else None
        )
        if default_user_hub is None:
            raise ImportDatabaseError(
                "Cannot assign users not present in the CSV when the import "
                "contains multiple departments."
            )

        user_records: dict[str, dict[str, Any]] = {
            definition.code: {
                "location_id": default_user_hub,
                "name": definition.display_name,
                "barcode": definition.code,
                "user_code": definition.code,
                "source_storage_id": None,
                "source_room_id": None,
            }
            for definition in inventory.users.definitions
        }
        for row in inventory.rows:
            code = user_code_for_row(row.values)
            if code is None:
                continue
            if is_temporary_user_row(row.values):
                location_id = location_ids[int(row.value("Roomid"))]
                source_storage_id = int(row.value("Storageid"))
                source_room_id = None
            else:
                location_id = default_user_hub
                source_storage_id = None
                source_room_id = int(row.value("Roomid"))
            existing = user_records.setdefault(
                code,
                {
                    "location_id": location_id,
                    "name": inventory.users.by_code.get(code, code),
                    "barcode": code,
                    "user_code": code,
                    "source_storage_id": source_storage_id,
                    "source_room_id": source_room_id,
                },
            )
            existing.update(
                {
                    "location_id": location_id,
                    "source_storage_id": source_storage_id,
                    "source_room_id": source_room_id,
                }
            )

        _execute_many(
            connection,
            """
            INSERT INTO sub_locations (
                location_id,
                name,
                kind,
                source_storage_id,
                source_room_id,
                barcode,
                user_code,
                is_active
            ) VALUES (
                :location_id,
                :name,
                'USER',
                :source_storage_id,
                :source_room_id,
                :barcode,
                :user_code,
                1
            )
            ON DUPLICATE KEY UPDATE
                location_id = VALUES(location_id),
                name = VALUES(name),
                source_storage_id = VALUES(source_storage_id),
                source_room_id = VALUES(source_room_id),
                barcode = VALUES(barcode),
                is_active = 1
            """,
            list(user_records.values()),
        )

        room_by_source = {
            int(row["source_room_id"]): int(row["id"])
            for row in connection.execute(
                text(
                    """
                    SELECT id, source_room_id
                    FROM sub_locations
                    WHERE kind = 'ROOM' AND source_room_id IS NOT NULL
                    """
                )
            ).mappings()
        }
        storage_by_source = {
            int(row["source_storage_id"]): int(row["id"])
            for row in connection.execute(
                text(
                    """
                    SELECT id, source_storage_id
                    FROM sub_locations
                    WHERE kind = 'STORAGE' AND source_storage_id IS NOT NULL
                    """
                )
            ).mappings()
        }
        user_by_code = {
            str(row["user_code"]): int(row["id"])
            for row in connection.execute(
                text(
                    """
                    SELECT id, user_code
                    FROM sub_locations
                    WHERE kind = 'USER' AND user_code IS NOT NULL
                    """
                )
            ).mappings()
        }
        sub_location_ids = {
            "ROOM": room_by_source,
            "STORAGE": storage_by_source,
            "USER": user_by_code,
        }
        accepted_type_records = [
            {
                "sub_location_id": sub_location_ids[kind][source_id],
                "location_type": location_type,
            }
            for (kind, source_id), location_types in sorted(
                _physical_location_types(inventory).items()
            )
            for location_type in sorted(location_types)
        ]
        _execute_many(
            connection,
            """
            INSERT IGNORE INTO sub_location_location_types (
                sub_location_id,
                location_type
            ) VALUES (
                :sub_location_id,
                :location_type
            )
            """,
            accepted_type_records,
        )
        return {
            "ROOM": room_by_source,
            "STORAGE": storage_by_source,
            "USER": user_by_code,
        }

    def _upsert_compounds(
        self,
        connection: Connection,
        inventory: ParsedInventory,
    ) -> None:
        records = _unique_by(
            inventory.rows,
            key=lambda row: int(row.value("Klaraid")),
            values=lambda row: {
                "cims_id": int(row.value("Klaraid")),
                "name_prefix": row.nullable("prefix"),
                "name": row.value("prodnam"),
                "cas_number": _strip_protection_apostrophe(
                    row.nullable("cas")
                ),
                "reach_number": row.nullable("Reach"),
                "index_number": row.nullable("indexnr"),
                "internal_references": row.nullable("Internnummer"),
            },
            description="compound",
        )
        _execute_many(
            connection,
            """
            INSERT INTO compound (
                cims_id,
                name_prefix,
                name,
                cas_number,
                reach_number,
                index_number,
                internal_references,
                is_active
            ) VALUES (
                :cims_id,
                :name_prefix,
                :name,
                :cas_number,
                :reach_number,
                :index_number,
                :internal_references,
                1
            )
            ON DUPLICATE KEY UPDATE
                name_prefix = VALUES(name_prefix),
                name = VALUES(name),
                cas_number = VALUES(cas_number),
                reach_number = VALUES(reach_number),
                index_number = VALUES(index_number),
                internal_references = VALUES(internal_references),
                is_active = 1
            """,
            list(records.values()),
        )

    def _upsert_registrations(
        self,
        connection: Connection,
        inventory: ParsedInventory,
        batch_id: int,
        department_ids: Mapping[int, int],
        sub_location_ids: Mapping[str, Mapping[int | str, int]],
    ) -> dict[tuple[int, int], int]:
        grouped: dict[tuple[int, int], list[InventoryRow]] = defaultdict(list)
        for row in inventory.rows:
            grouped[
                (int(row.value("Year")), int(row.value("Inventoryid")))
            ].append(row)

        parameters = []
        for (year, inventory_id), rows in grouped.items():
            first = rows[0]
            max_rows = [
                row
                for row in rows
                if row.record_kind == "MAX_STORED"
            ]
            max_values = {
                (row.value("amount"), row.value("unit"))
                for row in max_rows
            }
            if len(max_values) > 1:
                raise ImportDatabaseError(
                    f"Registration {year}/{inventory_id} has conflicting "
                    "Max lagrad mängd values."
                )
            max_value, max_unit = (
                next(iter(max_values))
                if max_values
                else (None, None)
            )
            parameters.append(
                {
                    "source_year": year,
                    "source_inventory_id": inventory_id,
                    "cims_id": int(first.value("Klaraid")),
                    "department_id": department_ids[
                        int(first.value("Orgid"))
                    ],
                    "home_sub_location_id": _home_sub_location_id(
                        first,
                        sub_location_ids,
                    ),
                    "local_name": first.nullable("Egetnamn"),
                    "comment_text": first.nullable("Kommentar"),
                    "max_stored_quantity_value": (
                        Decimal(max_value) if max_value else None
                    ),
                    "max_stored_quantity_unit": max_unit,
                    "discarded_at": _date(first, "kasserad"),
                    "import_batch_id": batch_id,
                }
            )

        _execute_many(
            connection,
            """
            INSERT INTO inventory_registrations (
                source_year,
                source_inventory_id,
                cims_id,
                department_id,
                home_sub_location_id,
                local_name,
                comment_text,
                max_stored_quantity_value,
                max_stored_quantity_unit,
                discarded_at,
                import_batch_id
            ) VALUES (
                :source_year,
                :source_inventory_id,
                :cims_id,
                :department_id,
                :home_sub_location_id,
                :local_name,
                :comment_text,
                :max_stored_quantity_value,
                :max_stored_quantity_unit,
                :discarded_at,
                :import_batch_id
            )
            ON DUPLICATE KEY UPDATE
                cims_id = VALUES(cims_id),
                department_id = VALUES(department_id),
                home_sub_location_id = VALUES(home_sub_location_id),
                local_name = VALUES(local_name),
                comment_text = VALUES(comment_text),
                max_stored_quantity_value = VALUES(max_stored_quantity_value),
                max_stored_quantity_unit = VALUES(max_stored_quantity_unit),
                discarded_at = VALUES(discarded_at),
                import_batch_id = VALUES(import_batch_id)
            """,
            parameters,
        )
        return {
            (int(row["source_year"]), int(row["source_inventory_id"])): int(
                row["id"]
            )
            for row in connection.execute(
                text(
                    """
                    SELECT id, source_year, source_inventory_id
                    FROM inventory_registrations
                    WHERE source_year IS NOT NULL
                    """
                )
            ).mappings()
        }

    def _upsert_bottles(
        self,
        connection: Connection,
        inventory: ParsedInventory,
        batch_id: int,
        supplier_ids: Mapping[int, int],
        sub_location_ids: Mapping[str, Mapping[int | str, int]],
        registration_ids: Mapping[tuple[int, int], int],
    ) -> None:
        parameters = []
        for row in inventory.rows:
            if (
                row.record_kind != "BOTTLE"
                or not row.is_materializable
            ):
                continue
            sub_location_id = _current_sub_location_id(
                row,
                sub_location_ids,
            )
            status = _bottle_status(row, sub_location_id, sub_location_ids)
            expiry_raw = row.nullable("bastfore")
            discarded_at = _bottle_discarded_at(row)
            parameters.append(
                {
                    "bottle_id": row.bottle_id,
                    "cims_id": int(row.value("Klaraid")),
                    "inventory_registration_id": registration_ids[
                        (
                            int(row.value("Year")),
                            int(row.value("Inventoryid")),
                        )
                    ],
                    "source_transaction_year": int(row.value("Year")),
                    "source_transaction_id": int(row.value("transid")),
                    "source_record_type": row.value("transtyp"),
                    "sub_location_id": sub_location_id,
                    "location_type": row.location_type,
                    "quantity_value": _decimal(row, "amount"),
                    "quantity_unit": row.nullable("unit"),
                    "normalized_quantity_value": _decimal(
                        row,
                        "normalisedamount",
                    ),
                    "normalized_quantity_unit": row.nullable(
                        "normalicedunit"
                    ),
                    "item_count": _int(row, "antal"),
                    "supplier_id": supplier_ids[
                        int(row.value("Supplierid"))
                    ],
                    "purchaser_reference": row.nullable("Beställare"),
                    "article_number": row.nullable("artnr"),
                    "concentration": row.nullable("conc"),
                    "package_size": row.nullable("pack_size"),
                    "package_unit": row.nullable("pack_unit"),
                    "quality": row.nullable("quality"),
                    "batch_number": row.nullable("batch"),
                    "expiry_raw": expiry_raw,
                    "expiry_date": _parse_expiry_date(expiry_raw),
                    "free_text": row.nullable("Fritext"),
                    "import_country": row.nullable("Importland"),
                    "status": status,
                    "is_placeholder_id": int(row.is_placeholder_id),
                    "discarded_at": discarded_at,
                    "discard_reason": _bottle_discard_reason(row),
                    "import_batch_id": batch_id,
                    "import_row_number": row.row_number,
                }
            )
        _execute_many(
            connection,
            """
            INSERT INTO bottles (
                bottle_id,
                cims_id,
                inventory_registration_id,
                source_transaction_year,
                source_transaction_id,
                source_record_type,
                sub_location_id,
                location_type,
                quantity_value,
                quantity_unit,
                normalized_quantity_value,
                normalized_quantity_unit,
                item_count,
                supplier_id,
                purchaser_reference,
                article_number,
                concentration,
                package_size,
                package_unit,
                quality,
                batch_number,
                expiry_raw,
                expiry_date,
                free_text,
                import_country,
                status,
                is_placeholder_id,
                discarded_at,
                discard_reason,
                import_batch_id,
                import_row_number
            ) VALUES (
                :bottle_id,
                :cims_id,
                :inventory_registration_id,
                :source_transaction_year,
                :source_transaction_id,
                :source_record_type,
                :sub_location_id,
                :location_type,
                :quantity_value,
                :quantity_unit,
                :normalized_quantity_value,
                :normalized_quantity_unit,
                :item_count,
                :supplier_id,
                :purchaser_reference,
                :article_number,
                :concentration,
                :package_size,
                :package_unit,
                :quality,
                :batch_number,
                :expiry_raw,
                :expiry_date,
                :free_text,
                :import_country,
                :status,
                :is_placeholder_id,
                :discarded_at,
                :discard_reason,
                :import_batch_id,
                :import_row_number
            )
            ON DUPLICATE KEY UPDATE
                cims_id = VALUES(cims_id),
                inventory_registration_id = VALUES(inventory_registration_id),
                source_transaction_year = VALUES(source_transaction_year),
                source_transaction_id = VALUES(source_transaction_id),
                source_record_type = VALUES(source_record_type),
                sub_location_id = VALUES(sub_location_id),
                location_type = COALESCE(
                    VALUES(location_type), location_type
                ),
                quantity_value = VALUES(quantity_value),
                quantity_unit = VALUES(quantity_unit),
                normalized_quantity_value = VALUES(normalized_quantity_value),
                normalized_quantity_unit = VALUES(normalized_quantity_unit),
                item_count = VALUES(item_count),
                supplier_id = VALUES(supplier_id),
                purchaser_reference = VALUES(purchaser_reference),
                article_number = VALUES(article_number),
                concentration = VALUES(concentration),
                package_size = VALUES(package_size),
                package_unit = VALUES(package_unit),
                quality = VALUES(quality),
                batch_number = VALUES(batch_number),
                expiry_raw = VALUES(expiry_raw),
                expiry_date = VALUES(expiry_date),
                free_text = VALUES(free_text),
                import_country = VALUES(import_country),
                status = VALUES(status),
                is_placeholder_id = VALUES(is_placeholder_id),
                discarded_at = VALUES(discarded_at),
                discard_reason = VALUES(discard_reason),
                import_batch_id = VALUES(import_batch_id),
                import_row_number = VALUES(import_row_number)
            """,
            parameters,
        )

    def _insert_bottle_events(
        self,
        connection: Connection,
        inventory: ParsedInventory,
        sub_location_ids: Mapping[str, Mapping[int | str, int]],
    ) -> None:
        parameters = []
        for row in inventory.rows:
            if (
                row.record_kind != "BOTTLE"
                or not row.is_materializable
            ):
                continue
            destination_id = _current_sub_location_id(
                row,
                sub_location_ids,
            )
            inference_note = (
                " Egenskap was blank and the bottle location_type was inferred "
                "from its unambiguous physical sub-location."
                if row.location_type_source
                == "INFERRED_FROM_SUB_LOCATION"
                else ""
            )
            discard_note = (
                (
                    " Source kasserad date marks the linked bottle as "
                    "DISCARDED."
                )
                if row.value("kasserad")
                else ""
            )
            parameters.append(
                {
                    "bottle_id": row.bottle_id,
                    "event_type": "IMPORTED",
                    "to_sub_location_id": destination_id,
                    "new_status": _bottle_status(
                        row,
                        destination_id,
                        sub_location_ids,
                    ),
                    "new_location_type": row.location_type,
                    "note": (
                        f"Imported {row.value('transtyp')} transaction "
                        f"{row.value('transid')} from "
                        f"{inventory.source_path.name}, source row "
                        f"{row.row_number}.{inference_note}{discard_note}"
                    ),
                }
            )
        _execute_many(
            connection,
            """
            INSERT INTO bottle_events (
                bottle_id,
                event_type,
                to_sub_location_id,
                new_status,
                new_location_type,
                note
            ) VALUES (
                :bottle_id,
                'IMPORTED',
                :to_sub_location_id,
                :new_status,
                :new_location_type,
                :note
            )
            """,
            parameters,
        )

    def _link_staging_rows(
        self,
        connection: Connection,
        inventory: ParsedInventory,
        batch_id: int,
        registration_ids: Mapping[tuple[int, int], int],
    ) -> None:
        parameters = []
        for row in inventory.rows:
            parameters.append(
                {
                    "import_batch_id": batch_id,
                    "source_row_number": row.row_number,
                    "cims_id": int(row.value("Klaraid")),
                    "inventory_registration_id": registration_ids[
                        (
                            int(row.value("Year")),
                            int(row.value("Inventoryid")),
                        )
                    ],
                    "bottle_id": (
                        row.bottle_id
                        if (
                            row.record_kind == "BOTTLE"
                            and row.is_materializable
                        )
                        else None
                    ),
                    "validation_status": (
                        "WARNING" if row.warnings else "IMPORTED"
                    ),
                }
            )
        _execute_many(
            connection,
            """
            UPDATE import_staging_rows
            SET
                validation_status = :validation_status,
                cims_id = :cims_id,
                inventory_registration_id = :inventory_registration_id,
                bottle_id = :bottle_id
            WHERE import_batch_id = :import_batch_id
              AND source_row_number = :source_row_number
            """,
            parameters,
        )

    def _complete_batch(
        self,
        connection: Connection,
        inventory: ParsedInventory,
        batch_id: int,
    ) -> None:
        report = inventory.report()
        report["committed_tables"] = {
            "bottle_rows": report["materializable_bottle_rows"],
            "compounds": len(
                {row.value("Klaraid") for row in inventory.rows}
            ),
            "inventory_registrations": len(
                {
                    (row.value("Year"), row.value("Inventoryid"))
                    for row in inventory.rows
                }
            ),
            "staging_rows": report["total_rows"],
        }
        connection.execute(
            text(
                """
                UPDATE import_batches
                SET
                    status = 'IMPORTED',
                    completed_at = CURRENT_TIMESTAMP,
                    summary = CAST(:summary AS JSON)
                WHERE id = :batch_id
                """
            ),
            {
                "batch_id": batch_id,
                "summary": json.dumps(
                    report,
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            },
        )


def _execute_many(
    connection: Connection,
    statement: str,
    parameters: Sequence[Mapping[str, Any]],
) -> None:
    if parameters:
        connection.execute(text(statement), list(parameters))


def _physical_location_types(
    inventory: ParsedInventory,
) -> dict[tuple[str, int], set[str]]:
    result: dict[tuple[str, int], set[str]] = defaultdict(set)
    for row in inventory.rows:
        if (
            row.record_kind != "BOTTLE"
            or not row.is_materializable
            or row.location_type is None
        ):
            continue
        key = physical_destination_key(row.values)
        if key is not None:
            result[key].add(row.location_type)
    return dict(result)


def _unique_by(
    rows: Iterable[InventoryRow],
    *,
    key,
    values,
    description: str,
    compare_ignore_fields: frozenset[str] = frozenset(),
) -> dict[Any, dict[str, Any]]:
    records: dict[Any, dict[str, Any]] = {}
    ignored = set(compare_ignore_fields)
    for row in rows:
        record_key = key(row)
        record = values(row)
        existing = records.get(record_key)
        if existing is None:
            records[record_key] = record
            continue
        comparable = {
            name: value
            for name, value in record.items()
            if name not in ignored
        }
        existing_comparable = {
            name: value
            for name, value in existing.items()
            if name not in ignored
        }
        if comparable != existing_comparable:
            raise ImportDatabaseError(
                f"Conflicting {description} source values for "
                f"{record_key!r}."
            )
    return records


def _lookup_by_source_id(
    connection: Connection,
    table: str,
    source_column: str,
    records: Mapping[Any, Mapping[str, Any]],
) -> dict[int, int]:
    if not records:
        return {}
    allowed_tables = {"departments", "suppliers"}
    if table not in allowed_tables or source_column not in {
        "source_org_id",
        "source_supplier_id",
    }:
        raise ImportDatabaseError("Unexpected lookup table request.")
    rows = connection.execute(
        text(
            f"SELECT id, {source_column} "
            f"FROM {table} WHERE {source_column} IS NOT NULL"
        )
    ).mappings()
    source_keys = set(records)
    return {
        int(row[source_column]): int(row["id"])
        for row in rows
        if int(row[source_column]) in source_keys
    }


def _current_sub_location_id(
    row: InventoryRow,
    sub_location_ids: Mapping[str, Mapping[int | str, int]],
) -> int:
    code = user_code_for_row(row.values)
    if code is not None:
        return int(sub_location_ids["USER"][code])
    storage_id = row.value("Storageid")
    if storage_id:
        return int(sub_location_ids["STORAGE"][int(storage_id)])
    return int(sub_location_ids["ROOM"][int(row.value("Roomid"))])


def _home_sub_location_id(
    row: InventoryRow,
    sub_location_ids: Mapping[str, Mapping[int | str, int]],
) -> int:
    if is_personal_user_row(row.values):
        code = row.value("RoomBarcodeId")
        return int(sub_location_ids["USER"][code])
    return int(
        sub_location_ids["ROOM"][int(row.value("Roomid"))]
    )


def _bottle_status(
    row: InventoryRow,
    sub_location_id: int,
    sub_location_ids: Mapping[str, Mapping[int | str, int]],
) -> str:
    if row.value("Discarded") or row.value("kasserad"):
        return "DISCARDED"
    user_locations = set(sub_location_ids["USER"].values())
    return (
        "CHECKED_OUT"
        if sub_location_id in user_locations
        else "AVAILABLE"
    )


def _bottle_discarded_at(row: InventoryRow) -> date | None:
    return _date(row, "Discarded") or _date(row, "kasserad")


def _bottle_discard_reason(row: InventoryRow) -> str | None:
    has_transaction_discard = bool(row.value("Discarded"))
    has_registration_discard = bool(row.value("kasserad"))
    if has_transaction_discard and has_registration_discard:
        return "Imported source Discarded and kasserad dates."
    if has_transaction_discard:
        return "Imported source Discarded date."
    if has_registration_discard:
        return "Imported source kasserad date."
    return None


def _int(row: InventoryRow, field: str) -> int | None:
    value = row.value(field)
    return int(value) if value else None


def _decimal(row: InventoryRow, field: str) -> Decimal | None:
    value = row.value(field)
    return Decimal(value) if value else None


def _date(row: InventoryRow, field: str) -> date | None:
    value = row.value(field)
    return date.fromisoformat(value) if value else None


def _parse_expiry_date(raw_value: str | None) -> date | None:
    if not raw_value or raw_value == "0":
        return None
    try:
        return date.fromisoformat(raw_value)
    except ValueError as exc:
        raise ImportDatabaseError(
            f"Invalid validated expiry date {raw_value!r}."
        ) from exc


def _strip_protection_apostrophe(value: str | None) -> str | None:
    if value is None:
        return None
    return value.removeprefix("'") or None

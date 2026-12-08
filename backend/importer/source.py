from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Mapping, Sequence

from .contracts import (
    BOTTLE_TRANSACTION_TYPES,
    EXPECTED_HEADERS,
    LOCATION_TYPE_VALUES,
    PHYSICAL_USER_FLOOR_ROOM_EXCEPTIONS,
    SOURCE_DELIMITER,
    SOURCE_ENCODING,
    TRANSACTION_RECORD_KINDS,
)


@dataclass(frozen=True)
class ValidationIssue:
    severity: str
    code: str
    message: str
    row_number: int | None = None
    field: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "row_number": self.row_number,
            "field": self.field,
        }


class SourceValidationError(RuntimeError):
    def __init__(self, message: str, issues: Sequence[ValidationIssue] = ()) -> None:
        super().__init__(message)
        self.issues = tuple(issues)


@dataclass(frozen=True)
class UserDefinition:
    code: str
    display_name: str
    source: str


@dataclass(frozen=True)
class UserCatalog:
    definitions: tuple[UserDefinition, ...]
    new_codes: tuple[str, ...]
    aliases: tuple[tuple[str, str, tuple[str, ...]], ...]
    candidate_codes: frozenset[str]
    issues: tuple[ValidationIssue, ...]

    @property
    def by_code(self) -> dict[str, str]:
        return {
            definition.code: definition.display_name
            for definition in self.definitions
        }


@dataclass(frozen=True)
class InventoryRow:
    row_number: int
    values: Mapping[str, str]
    record_kind: str
    bottle_id: str | None
    location_type: str | None
    location_type_source: str | None
    is_materializable: bool
    placement_block_reason: str | None
    is_placeholder_id: bool
    issues: tuple[ValidationIssue, ...]

    def value(self, field: str) -> str:
        return self.values[field].strip()

    def nullable(self, field: str) -> str | None:
        value = self.value(field)
        return value or None

    @property
    def has_errors(self) -> bool:
        return any(issue.severity == "ERROR" for issue in self.issues)

    @property
    def warnings(self) -> tuple[ValidationIssue, ...]:
        return tuple(
            issue for issue in self.issues if issue.severity == "WARNING"
        )


@dataclass(frozen=True)
class ParsedInventory:
    source_path: Path
    file_sha256: str
    headers: tuple[str, ...]
    rows: tuple[InventoryRow, ...]
    users: UserCatalog
    global_issues: tuple[ValidationIssue, ...]

    @property
    def issues(self) -> tuple[ValidationIssue, ...]:
        return tuple(self.global_issues) + tuple(
            issue for row in self.rows for issue in row.issues
        ) + tuple(self.users.issues)

    @property
    def error_count(self) -> int:
        return sum(issue.severity == "ERROR" for issue in self.issues)

    @property
    def warning_count(self) -> int:
        return sum(issue.severity == "WARNING" for issue in self.issues)

    @property
    def has_errors(self) -> bool:
        return self.error_count > 0

    def report(self) -> dict[str, Any]:
        record_counts = Counter(row.record_kind for row in self.rows)
        transaction_counts = Counter(row.value("transtyp") for row in self.rows)
        warning_codes = Counter(
            issue.code for issue in self.issues if issue.severity == "WARNING"
        )
        error_codes = Counter(
            issue.code for issue in self.issues if issue.severity == "ERROR"
        )
        row_error_numbers = {
            issue.row_number
            for issue in self.issues
            if issue.severity == "ERROR" and issue.row_number is not None
        }
        row_warning_numbers = {
            issue.row_number
            for issue in self.issues
            if issue.severity == "WARNING" and issue.row_number is not None
        }
        bottle_rows = [
            row
            for row in self.rows
            if row.record_kind == "BOTTLE"
        ]

        return {
            "source_file": str(self.source_path),
            "sha256": self.file_sha256,
            "encoding": SOURCE_ENCODING,
            "delimiter": SOURCE_DELIMITER,
            "header_count": len(self.headers),
            "total_rows": len(self.rows),
            "valid_rows": len(self.rows) - len(
                row_error_numbers | row_warning_numbers
            ),
            "warning_rows": len(row_warning_numbers - row_error_numbers),
            "error_rows": len(row_error_numbers),
            "warning_count": self.warning_count,
            "error_count": self.error_count,
            "record_counts": dict(sorted(record_counts.items())),
            "transaction_counts": dict(sorted(transaction_counts.items())),
            "bottle_rows": len(bottle_rows),
            "barcoded_bottles": sum(
                not row.is_placeholder_id for row in bottle_rows
            ),
            "placeholder_bottles": sum(
                row.is_placeholder_id for row in bottle_rows
            ),
            "discarded_bottles": sum(
                bool(row.value("Discarded") or row.value("kasserad"))
                for row in bottle_rows
            ),
            "source_discarded_bottles": sum(
                bool(row.value("Discarded")) for row in bottle_rows
            ),
            "kasserad_bottles": sum(
                bool(row.value("kasserad")) for row in bottle_rows
            ),
            "source_blank_location_types": sum(
                not row.value("Egenskap") for row in bottle_rows
            ),
            "blank_location_types": sum(
                not row.location_type for row in bottle_rows
            ),
            "inferred_location_types": sum(
                row.location_type_source == "INFERRED_FROM_SUB_LOCATION"
                for row in bottle_rows
            ),
            "deferred_location_types": sum(
                row.location_type is None for row in bottle_rows
            ),
            "materialized_deferred_location_types": sum(
                row.is_materializable and row.location_type is None
                for row in bottle_rows
            ),
            "materializable_bottle_rows": sum(
                row.is_materializable for row in bottle_rows
            ),
            "blocked_bottle_rows": sum(
                not row.is_materializable for row in bottle_rows
            ),
            "blocked_bottle_reasons": dict(
                sorted(
                    Counter(
                        row.placement_block_reason
                        for row in bottle_rows
                        if row.placement_block_reason
                    ).items()
                )
            ),
            "warning_codes": dict(sorted(warning_codes.items())),
            "error_codes": dict(sorted(error_codes.items())),
            "new_users": list(self.users.new_codes),
            "user_aliases": [
                {
                    "code": code,
                    "configured_name": configured_name,
                    "source_names": list(source_names),
                }
                for code, configured_name, source_names in self.users.aliases
            ],
            "issue_sample": [
                issue.to_dict() for issue in self.issues[:100]
            ],
        }


def parse_inventory(
    source_path: str | Path,
    users_path: str | Path | None = None,
) -> ParsedInventory:
    source = Path(source_path)
    users_file = (
        Path(users_path)
        if users_path is not None
        else source.with_name("CIMS_users.txt")
    )
    if not source.is_file():
        raise FileNotFoundError(f"Inventory CSV not found: {source}")

    source_bytes = source.read_bytes()
    try:
        source_text = source_bytes.decode(SOURCE_ENCODING)
    except UnicodeDecodeError as exc:
        issue = ValidationIssue(
            "ERROR",
            "source_encoding",
            f"{source} is not valid {SOURCE_ENCODING}: {exc}",
        )
        raise SourceValidationError(str(issue.message), (issue,)) from exc

    reader = csv.DictReader(
        io.StringIO(source_text, newline=""),
        delimiter=SOURCE_DELIMITER,
        strict=True,
    )
    headers = tuple(reader.fieldnames or ())
    if headers != EXPECTED_HEADERS:
        missing = [header for header in EXPECTED_HEADERS if header not in headers]
        extra = [header for header in headers if header not in EXPECTED_HEADERS]
        issue = ValidationIssue(
            "ERROR",
            "header_mismatch",
            (
                "Inventory headers do not exactly match the 48-column import "
                f"contract; missing={missing!r}, extra={extra!r}, "
                f"received={list(headers)!r}"
            ),
        )
        raise SourceValidationError(issue.message, (issue,))

    raw_rows: list[tuple[int, dict[str, str]]] = []
    structural_issues: list[ValidationIssue] = []
    try:
        for offset, row in enumerate(reader, start=2):
            if None in row:
                structural_issues.append(
                    ValidationIssue(
                        "ERROR",
                        "extra_columns",
                        "Row has more values than the header.",
                        offset,
                    )
                )
            missing_values = [
                header for header, value in row.items()
                if header is not None and value is None
            ]
            if missing_values:
                structural_issues.append(
                    ValidationIssue(
                        "ERROR",
                        "missing_columns",
                        (
                            "Row has fewer values than the header: "
                            f"{missing_values!r}"
                        ),
                        offset,
                    )
                )
            raw_rows.append(
                (
                    offset,
                    {
                        header: row.get(header) or ""
                        for header in EXPECTED_HEADERS
                    },
                )
            )
    except csv.Error as exc:
        issue = ValidationIssue(
            "ERROR",
            "csv_syntax",
            f"Invalid semicolon-separated CSV near line {reader.line_num}: {exc}",
            reader.line_num,
        )
        raise SourceValidationError(issue.message, (issue,)) from exc

    users = _build_user_catalog(raw_rows, users_file)
    rows, row_uniqueness_issues = _validate_rows(raw_rows)
    rows = _reconcile_bottle_placements(rows)

    return ParsedInventory(
        source_path=source.resolve(),
        file_sha256=hashlib.sha256(source_bytes).hexdigest(),
        headers=headers,
        rows=tuple(rows),
        users=users,
        global_issues=tuple(structural_issues + row_uniqueness_issues),
    )


def is_personal_user_row(values: Mapping[str, str]) -> bool:
    return (
        values["floor"].strip() == "Users CIMS"
        and values["Room"].strip() not in PHYSICAL_USER_FLOOR_ROOM_EXCEPTIONS
        and bool(values["RoomBarcodeId"].strip())
    )


def is_temporary_user_row(values: Mapping[str, str]) -> bool:
    return (
        values["Storage"].strip().startswith("Temporary users|")
        and bool(values["StorageBarcodeId"].strip())
    )


def user_code_for_row(values: Mapping[str, str]) -> str | None:
    if is_personal_user_row(values):
        return values["RoomBarcodeId"].strip()
    if is_temporary_user_row(values):
        return values["StorageBarcodeId"].strip()
    return None


def physical_destination_key(
    values: Mapping[str, str],
) -> tuple[str, int] | None:
    if user_code_for_row(values) is not None:
        return None
    storage_id = values["Storageid"].strip()
    source_id = storage_id or values["Roomid"].strip()
    try:
        identifier = int(source_id)
    except (TypeError, ValueError):
        return None
    return ("STORAGE" if storage_id else "ROOM"), identifier


def _build_user_catalog(
    raw_rows: Sequence[tuple[int, Mapping[str, str]]],
    users_file: Path,
) -> UserCatalog:
    configured: dict[str, str] = {}
    issues: list[ValidationIssue] = []

    if users_file.is_file():
        for line_number, raw_line in enumerate(
            users_file.read_text(encoding="utf-8-sig").splitlines(),
            start=1,
        ):
            line = raw_line.strip()
            if not line:
                continue
            if ";" not in line:
                issues.append(
                    ValidationIssue(
                        "ERROR",
                        "user_file_format",
                        f"{users_file}:{line_number} must contain "
                        "'user_code;display_name'.",
                        field="users_file",
                    )
                )
                continue
            code, display_name = (part.strip() for part in line.split(";", 1))
            if not code or not display_name:
                issues.append(
                    ValidationIssue(
                        "ERROR",
                        "user_file_format",
                        f"{users_file}:{line_number} has a blank code or name.",
                        field="users_file",
                    )
                )
                continue
            existing = configured.get(code)
            if existing is not None and existing != display_name:
                issues.append(
                    ValidationIssue(
                        "ERROR",
                        "duplicate_user",
                        (
                            f"{users_file} defines {code!r} as both "
                            f"{existing!r} and {display_name!r}."
                        ),
                        field="users_file",
                    )
                )
                continue
            configured[code] = display_name
    elif users_file:
        issues.append(
            ValidationIssue(
                "WARNING",
                "user_file_missing",
                f"User file was not found: {users_file}",
                field="users_file",
            )
        )

    candidates: dict[str, set[str]] = defaultdict(set)
    for _, values in raw_rows:
        code = user_code_for_row(values)
        if code is None:
            continue
        if is_temporary_user_row(values):
            display_name = values["Storage"].split("|", 1)[1].strip()
        else:
            display_name = values["Room"].strip()
        if display_name:
            candidates[code].add(display_name)

    aliases: list[tuple[str, str, tuple[str, ...]]] = []
    new_codes: list[str] = []
    definitions = {
        code: UserDefinition(code, display_name, "USERS_FILE")
        for code, display_name in configured.items()
    }

    for code in sorted(candidates):
        source_names = tuple(sorted(candidates[code]))
        if code in configured:
            if source_names != (configured[code],):
                aliases.append((code, configured[code], source_names))
                issues.append(
                    ValidationIssue(
                        "WARNING",
                        "user_alias",
                        (
                            f"User {code} is {configured[code]!r} in the user "
                            f"file and {source_names!r} in the CSV."
                        ),
                    )
                )
        else:
            if len(source_names) != 1:
                issues.append(
                    ValidationIssue(
                        "ERROR",
                        "ambiguous_new_user",
                        (
                            f"New user {code} has conflicting CSV names: "
                            f"{source_names!r}"
                        ),
                    )
                )
                continue
            new_codes.append(code)
            definitions[code] = UserDefinition(
                code,
                source_names[0],
                "CSV",
            )
            issues.append(
                ValidationIssue(
                    "WARNING",
                    "new_csv_user",
                    f"CSV introduces user {code} ({source_names[0]}).",
                )
            )

    return UserCatalog(
        definitions=tuple(
            definitions[code] for code in sorted(definitions)
        ),
        new_codes=tuple(sorted(new_codes)),
        aliases=tuple(sorted(aliases)),
        candidate_codes=frozenset(candidates),
        issues=tuple(issues),
    )


def _validate_rows(
    raw_rows: Sequence[tuple[int, dict[str, str]]],
) -> tuple[list[InventoryRow], list[ValidationIssue]]:
    rows: list[InventoryRow] = []
    uniqueness_issues: list[ValidationIssue] = []
    seen_barcodes: dict[str, int] = {}
    seen_transactions: dict[tuple[int, int], int] = {}
    compound_metadata: dict[int, tuple[str, ...]] = {}
    registration_metadata: dict[tuple[int, int], tuple[str, ...]] = {}

    for row_number, values in raw_rows:
        issues: list[ValidationIssue] = []
        transaction_type = values["transtyp"].strip()
        record_kind = TRANSACTION_RECORD_KINDS.get(
            transaction_type,
            "UNKNOWN",
        )

        if record_kind == "UNKNOWN":
            _issue(
                issues,
                "ERROR",
                "unknown_transaction_type",
                "Unknown transaction type.",
                row_number,
                "transtyp",
            )

        year = _integer(
            values,
            "Year",
            row_number,
            issues,
            required=True,
        )
        inventory_id = _integer(
            values,
            "Inventoryid",
            row_number,
            issues,
            required=True,
        )
        klara_id = _integer(
            values,
            "Klaraid",
            row_number,
            issues,
            required=True,
        )
        _integer(
            values,
            "Orgid",
            row_number,
            issues,
            required=True,
        )
        room_id = _integer(
            values,
            "Roomid",
            row_number,
            issues,
            required=True,
        )
        storage_id = _integer(
            values,
            "Storageid",
            row_number,
            issues,
        )
        transaction_id = _integer(
            values,
            "transid",
            row_number,
            issues,
            required=record_kind != "ROOM_PLACEMENT",
        )
        _integer(
            values,
            "Supplierid",
            row_number,
            issues,
            required=True,
        )

        for field in ("amount", "normalisedamount"):
            _decimal(
                values,
                field,
                row_number,
                issues,
            )
        _integer(values, "antal", row_number, issues)
        _date(values, "kasserad", row_number, issues)
        _date(values, "Discarded", row_number, issues)
        if values["bastfore"].strip() != "0":
            _date(values, "bastfore", row_number, issues)

        for value_field, unit_field in (
            ("amount", "unit"),
            ("normalisedamount", "normalicedunit"),
        ):
            has_value = bool(values[value_field].strip())
            has_unit = bool(values[unit_field].strip())
            if has_value != has_unit:
                _issue(
                    issues,
                    "ERROR",
                    "quantity_unit_pair",
                    f"{value_field} and {unit_field} must be populated together.",
                    row_number,
                    f"{value_field}/{unit_field}",
                )

        if not values["Room"].strip():
            _issue(
                issues,
                "ERROR",
                "missing_room",
                "Room is required.",
                row_number,
                "Room",
            )
        if not values["prodnam"].strip():
            _issue(
                issues,
                "ERROR",
                "product_name_missing",
                "prodnam is required.",
                row_number,
                "prodnam",
            )

        has_storage_name = bool(values["Storage"].strip())
        if (
            values["floor"].strip() == "Users CIMS"
            and values["Room"].strip()
            not in PHYSICAL_USER_FLOOR_ROOM_EXCEPTIONS
            and not values["RoomBarcodeId"].strip()
        ):
            _issue(
                issues,
                "ERROR",
                "personal_user_barcode_missing",
                "A personal Users CIMS room requires RoomBarcodeId.",
                row_number,
                "RoomBarcodeId",
            )
        if (
            values["Storage"].strip().startswith("Temporary users|")
            and not values["StorageBarcodeId"].strip()
        ):
            _issue(
                issues,
                "ERROR",
                "temporary_user_barcode_missing",
                "A Temporary users storage path requires StorageBarcodeId.",
                row_number,
                "StorageBarcodeId",
            )
        if storage_id is None and has_storage_name:
            _issue(
                issues,
                "ERROR",
                "storage_id_missing",
                "Storage is populated but Storageid is blank.",
                row_number,
                "Storageid",
            )
        if storage_id is not None and not has_storage_name:
            _issue(
                issues,
                "ERROR",
                "storage_name_missing",
                "Storageid is populated but Storage is blank.",
                row_number,
                "Storage",
            )
        if storage_id is not None and not values["StorageBarcodeId"].strip():
            _issue(
                issues,
                "WARNING",
                "storage_barcode_missing",
                (
                    f"Storageid {storage_id} has no StorageBarcodeId; "
                    "the stable Storageid will be used."
                ),
                row_number,
                "StorageBarcodeId",
            )
        if (
            not storage_id
            and values["StorageBarcodeId"].strip()
        ):
            _issue(
                issues,
                "ERROR",
                "storage_barcode_without_id",
                "StorageBarcodeId is populated but Storageid is blank.",
                row_number,
                "StorageBarcodeId",
            )

        location_type: str | None = None
        if record_kind == "BOTTLE":
            source_location_type = values["Egenskap"].strip()
            if not source_location_type:
                _issue(
                    issues,
                    "WARNING",
                    "blank_location_type",
                    "Egenskap is blank; the bottle remains unclassified.",
                    row_number,
                    "Egenskap",
                )
            elif source_location_type in LOCATION_TYPE_VALUES:
                location_type = LOCATION_TYPE_VALUES[source_location_type][0]
            else:
                _issue(
                    issues,
                    "WARNING",
                    "unknown_location_type",
                    (
                        f"Unknown Egenskap {source_location_type!r}; "
                        "the bottle remains unclassified."
                    ),
                    row_number,
                    "Egenskap",
                )

        is_placeholder = False
        bottle_id = values["Barcode"].strip() or None
        if record_kind == "BOTTLE":
            if bottle_id is None and transaction_id is not None:
                bottle_id = f"TMP-{transaction_id}"
                is_placeholder = True
                _issue(
                    issues,
                    "WARNING",
                    "placeholder_bottle_id",
                    (
                        f"Barcode is blank; candidate bottle ID {bottle_id} is "
                        "retained in staging only until a source barcode is "
                        "supplied."
                    ),
                    row_number,
                    "Barcode",
                )
            elif bottle_id is None:
                _issue(
                    issues,
                    "ERROR",
                    "bottle_identity_missing",
                    "Bottle row has neither Barcode nor transid.",
                    row_number,
                    "Barcode/transid",
                )

            if bottle_id is not None and bottle_id in seen_barcodes:
                _issue(
                    issues,
                    "ERROR",
                    "duplicate_barcode",
                    (
                        f"{bottle_id!r} was already used on row "
                        f"{seen_barcodes[bottle_id]}."
                    ),
                    row_number,
                    "Barcode",
                )
            elif bottle_id is not None:
                seen_barcodes[bottle_id] = row_number

        if year is not None and transaction_id is not None:
            transaction_key = (year, transaction_id)
            if transaction_key in seen_transactions:
                _issue(
                    issues,
                    "ERROR",
                    "duplicate_transaction",
                    (
                        f"Transaction {year}/{transaction_id} was already used "
                        f"on row {seen_transactions[transaction_key]}."
                    ),
                    row_number,
                    "Year/transid",
                )
            else:
                seen_transactions[transaction_key] = row_number

        if transaction_type in BOTTLE_TRANSACTION_TYPES and room_id is None:
            _issue(
                issues,
                "ERROR",
                "bottle_destination_missing",
                "Bottle row has no valid Roomid.",
                row_number,
                "Roomid",
            )

        if klara_id is not None:
            compound_key = (
                values["prefix"].strip(),
                values["prodnam"].strip(),
                values["cas"].strip(),
                values["Reach"].strip(),
                values["indexnr"].strip(),
                values["Internnummer"].strip(),
            )
            previous_compound = compound_metadata.get(klara_id)
            if (
                previous_compound is not None
                and previous_compound != compound_key
            ):
                _issue(
                    issues,
                    "ERROR",
                    "compound_metadata_conflict",
                    f"Klaraid {klara_id} has conflicting compound metadata.",
                    row_number,
                    "Klaraid",
                )
            else:
                compound_metadata[klara_id] = compound_key

        if year is not None and inventory_id is not None and klara_id is not None:
            registration_key = (year, inventory_id)
            current_registration = (
                str(klara_id),
                values["Orgid"].strip(),
                values["Roomid"].strip(),
                values["Egetnamn"].strip(),
                values["Kommentar"].strip(),
                values["kasserad"].strip(),
            )
            previous_registration = registration_metadata.get(
                registration_key
            )
            if (
                previous_registration is not None
                and previous_registration != current_registration
            ):
                _issue(
                    issues,
                    "ERROR",
                    "registration_metadata_conflict",
                    (
                        f"Inventoryid {year}/{inventory_id} has conflicting "
                        "registration metadata."
                    ),
                    row_number,
                    "Inventoryid",
                )
            else:
                registration_metadata[registration_key] = current_registration

        rows.append(
            InventoryRow(
                row_number=row_number,
                values=values,
                record_kind=record_kind,
                bottle_id=bottle_id,
                location_type=location_type,
                location_type_source=(
                    "SOURCE_EGENSKAP" if location_type is not None else None
                ),
                is_materializable=not is_placeholder,
                placement_block_reason=(
                    "bottle_barcode_missing" if is_placeholder else None
                ),
                is_placeholder_id=is_placeholder,
                issues=tuple(issues),
            )
        )

    source_years = sorted(
        {
            row.value("Year")
            for row in rows
            if row.value("Year")
        }
    )
    if len(source_years) > 1:
        uniqueness_issues.append(
            ValidationIssue(
                "ERROR",
                "multiple_source_years",
                f"One import must contain one source year; found {source_years}.",
                field="Year",
            )
        )

    return rows, uniqueness_issues


def _reconcile_bottle_placements(
    rows: Sequence[InventoryRow],
) -> list[InventoryRow]:
    destination_rows: dict[tuple[str, int], list[InventoryRow]] = defaultdict(
        list
    )
    for row in rows:
        if row.record_kind != "BOTTLE":
            continue
        key = physical_destination_key(row.values)
        if key is not None:
            destination_rows[key].append(row)

    inferred_types: dict[tuple[str, int], str] = {}
    destinations_with_unknown_types: set[tuple[str, int]] = set()
    for key, grouped_rows in destination_rows.items():
        known_types = {
            row.location_type
            for row in grouped_rows
            if row.location_type is not None
        }
        has_unknown_type = any(
            row.value("Egenskap") and row.location_type is None
            for row in grouped_rows
        )
        if has_unknown_type:
            destinations_with_unknown_types.add(key)
        if len(known_types) == 1 and not has_unknown_type:
            inferred_types[key] = next(iter(known_types))

    reconciled: list[InventoryRow] = []
    for row in rows:
        if row.record_kind != "BOTTLE":
            reconciled.append(row)
            continue

        key = physical_destination_key(row.values)
        if row.location_type is not None:
            reconciled.append(row)
            continue

        if key is None:
            if row.value("Egenskap"):
                reconciled.append(
                    _block_unresolved_bottle(
                        row,
                        "unknown_source_location_type",
                    )
                )
            else:
                reconciled.append(row)
            continue

        inferred_type = inferred_types.get(key)
        if inferred_type is not None:
            issues = tuple(
                replace(
                    issue,
                    code="location_type_inferred_from_sub_location",
                    message=(
                        f"Egenskap is blank; inferred location_type "
                        f"{inferred_type!r} from the current physical "
                        "sub-location."
                    ),
                )
                if issue.code == "blank_location_type"
                else issue
                for issue in row.issues
            )
            reconciled.append(
                replace(
                    row,
                    location_type=inferred_type,
                    location_type_source="INFERRED_FROM_SUB_LOCATION",
                    issues=issues,
                )
            )
            continue

        if row.value("Egenskap") or key in destinations_with_unknown_types:
            reconciled.append(
                _block_unresolved_bottle(
                    row,
                    "unknown_source_location_type",
                )
            )
            continue

        reconciled.append(row)

    return reconciled


def _block_unresolved_bottle(
    row: InventoryRow,
    reason: str,
) -> InventoryRow:
    issues = list(row.issues)
    issues.append(
        ValidationIssue(
            "WARNING",
            "bottle_location_type_requires_review",
            (
                "The bottle cannot be materialized because its location_type "
                f"is unresolved: {reason.replace('_', ' ')}."
            ),
            row.row_number,
            "Egenskap",
        )
    )
    return replace(
        row,
        is_materializable=False,
        placement_block_reason=reason,
        issues=tuple(issues),
    )


def _issue(
    target: list[ValidationIssue],
    severity: str,
    code: str,
    message: str,
    row_number: int | None = None,
    field: str | None = None,
) -> None:
    target.append(
        ValidationIssue(
            severity=severity,
            code=code,
            message=message,
            row_number=row_number,
            field=field,
        )
    )


def _integer(
    values: Mapping[str, str],
    field: str,
    row_number: int,
    issues: list[ValidationIssue],
    *,
    required: bool = False,
) -> int | None:
    value = values[field].strip()
    if not value:
        if required:
            _issue(
                issues,
                "ERROR",
                f"{field.lower()}_missing",
                f"{field} is required.",
                row_number,
                field,
            )
        return None
    try:
        parsed = int(value)
    except ValueError:
        _issue(
            issues,
            "ERROR",
            f"{field.lower()}_invalid",
            f"{field} must be an integer; received {value!r}.",
            row_number,
            field,
        )
        return None
    if parsed < 0:
        _issue(
            issues,
            "ERROR",
            f"{field.lower()}_negative",
            f"{field} must be non-negative; received {value!r}.",
            row_number,
            field,
        )
        return None
    return parsed


def _decimal(
    values: Mapping[str, str],
    field: str,
    row_number: int,
    issues: list[ValidationIssue],
) -> Decimal | None:
    value = values[field].strip()
    if not value:
        return None
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        _issue(
            issues,
            "ERROR",
            f"{field.lower()}_invalid",
            f"{field} must be numeric; received {value!r}.",
            row_number,
            field,
        )
        return None
    if parsed < 0:
        _issue(
            issues,
            "ERROR",
            f"{field.lower()}_negative",
            f"{field} must be non-negative; received {value!r}.",
            row_number,
            field,
        )
        return None
    return parsed


def _date(
    values: Mapping[str, str],
    field: str,
    row_number: int,
    issues: list[ValidationIssue],
) -> date | None:
    value = values[field].strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        _issue(
            issues,
            "ERROR",
            f"{field.lower()}_invalid",
            f"{field} must be YYYY-MM-DD; received {value!r}.",
            row_number,
            field,
        )
        return None


def raw_row_json(row: InventoryRow) -> str:
    return json.dumps(
        dict(row.values),
        ensure_ascii=False,
        separators=(",", ":"),
    )

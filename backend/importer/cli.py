from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError

from backend.settings import DatabaseConfigurationError, database_url

from .mysql import (
    DuplicateImportBatchError,
    ImportDatabaseError,
    InventoryImporter,
    MissingSchemaError,
)
from .source import ParsedInventory, SourceValidationError, parse_inventory


DEFAULT_INVENTORY = Path(
    "import/CBCS-YEARINVENTORY_2026-12-03-123400_2026.csv"
)
DEFAULT_USERS = Path("import/CIMS_users.txt")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cims-import",
        description=(
            "Validate or transactionally import the annual CIMS inventory CSV."
        ),
    )
    commands = parser.add_subparsers(dest="command", required=True)

    validate = commands.add_parser(
        "validate",
        help="Validate and profile an inventory CSV without database writes.",
    )
    _add_source_arguments(validate)
    _add_output_arguments(validate)

    import_command = commands.add_parser(
        "import",
        help=(
            "Validate the CSV and optionally commit it to MySQL when --commit "
            "is supplied."
        ),
    )
    _add_source_arguments(import_command)
    _add_output_arguments(import_command)
    import_command.add_argument(
        "--commit",
        action="store_true",
        help="Write the import to CIMS. Without this flag the command is a dry run.",
    )
    import_command.add_argument(
        "--database-url",
        help=(
            "SQLAlchemy MySQL URL. Defaults to CIMS_DATABASE_URL or localhost/"
            "CIMS using CIMS_DB_PASSWORD and the cims_user development user."
        ),
    )
    import_command.add_argument(
        "--mysql-login-path",
        help=(
            "MySQL login path created with mysql_config_editor, for example "
            "'cims'. Defaults to CIMS_MYSQL_LOGIN_PATH when set."
        ),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        inventory = parse_inventory(args.source, args.users_file)
        if args.command == "validate":
            result = inventory.report()
            result.update({"mode": "validation", "committed": False})
            _emit(args, inventory, result)
            return 1 if inventory.has_errors else 0

        result = inventory.report()
        result.update({"mode": "dry_run", "committed": False})
        if not args.commit:
            _emit(args, inventory, result)
            return 1 if inventory.has_errors else 0
        if inventory.has_errors:
            result["database_error"] = (
                "Import was not committed because source validation failed."
            )
            _emit(args, inventory, result)
            return 1

        engine = create_engine(
            database_url(args.database_url, args.mysql_login_path),
            pool_pre_ping=True,
        )
        try:
            batch_id = InventoryImporter(engine).commit(inventory)
        finally:
            engine.dispose()

        result.update(
            {
                "mode": "committed",
                "committed": True,
                "import_batch_id": batch_id,
            }
        )
        _emit(args, inventory, result)
        return 0
    except SourceValidationError as exc:
        error_result = {
            "mode": "validation",
            "committed": False,
            "error": str(exc),
            "issues": [issue.to_dict() for issue in exc.issues],
        }
        _write_report(getattr(args, "report", None), error_result)
        if getattr(args, "json", False):
            print(json.dumps(error_result, ensure_ascii=False, indent=2))
        else:
            print(f"Validation failed: {exc}", file=sys.stderr)
        return 1
    except (
        DuplicateImportBatchError,
        MissingSchemaError,
        ImportDatabaseError,
        DatabaseConfigurationError,
    ) as exc:
        error_result = {
            "mode": "database_import",
            "committed": False,
            "error": str(exc),
        }
        _write_report(getattr(args, "report", None), error_result)
        if getattr(args, "json", False):
            print(json.dumps(error_result, ensure_ascii=False, indent=2))
        else:
            print(f"Import failed: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        error_result = {
            "mode": "database_import",
            "committed": False,
            "error": str(exc),
        }
        _write_report(getattr(args, "report", None), error_result)
        if getattr(args, "json", False):
            print(json.dumps(error_result, ensure_ascii=False, indent=2))
        else:
            print(f"Database error: {exc}", file=sys.stderr)
        return 1


def _add_source_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "source",
        nargs="?",
        type=Path,
        default=DEFAULT_INVENTORY,
        help=f"Inventory CSV (default: {DEFAULT_INVENTORY}).",
    )
    parser.add_argument(
        "--users-file",
        type=Path,
        default=DEFAULT_USERS,
        help=f"Semicolon-separated user list (default: {DEFAULT_USERS}).",
    )


def _add_output_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the report as JSON.",
    )
    parser.add_argument(
        "--report",
        type=Path,
        help="Write the complete summary report to this JSON file.",
    )


def _emit(
    args: argparse.Namespace,
    inventory: ParsedInventory,
    result: dict,
) -> None:
    _write_report(args.report, result)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    _print_human_report(inventory, result)


def _write_report(path: Path | None, result: dict) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _print_human_report(
    inventory: ParsedInventory,
    result: dict,
) -> None:
    print(f"Source: {inventory.source_path}")
    print(f"SHA-256: {inventory.file_sha256}")
    print(f"Rows: {result['total_rows']:,}")
    print(
        "Bottles: "
        f"{result['bottle_rows']:,} "
        f"({result['barcoded_bottles']:,} barcoded, "
        f"{result['placeholder_bottles']:,} placeholders)"
    )
    print(
        "Placement: "
        f"{result['materializable_bottle_rows']:,} materializable, "
        f"{result['blocked_bottle_rows']:,} staged for review"
    )
    print(
        "Location types: "
        f"{result['inferred_location_types']:,} inferred from an unambiguous "
        "physical sub-location, "
        f"{result['materialized_deferred_location_types']:,} materialized "
        f"without a type, {result['blank_location_types']:,} unresolved source "
        "values"
    )
    print(
        "Validation: "
        f"{result['valid_rows']:,} valid, "
        f"{result['warning_rows']:,} warning rows, "
        f"{result['error_rows']:,} error rows"
    )
    if result["new_users"]:
        print("New CSV users: " + ", ".join(result["new_users"]))
    if result["user_aliases"]:
        aliases = ", ".join(
            f"{alias['code']} ({alias['configured_name']})"
            for alias in result["user_aliases"]
        )
        print("User aliases to review: " + aliases)
    if result["committed"]:
        print(f"Committed import batch: {result['import_batch_id']}")
    elif result["mode"] == "dry_run":
        print("Dry run only; no database changes were made.")
        print("Re-run with --commit to write the validated import.")
    elif inventory.has_errors:
        print("Import is invalid and cannot be committed.", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())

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
    ChemistryImportError,
    ChemistryImporter,
    DuplicateChemistryBatchError,
)
from .source import ChemistrySourceError, parse_chemistry


DEFAULT_WORKBOOK = Path("import/KLARA_2026-11-24_1023.xlsx")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cims-chemistry-import",
        description=(
            "Validate or transactionally import CIMS chemistry from the "
            "historical workbook."
        ),
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("validate", "Validate and profile chemistry source values."),
        (
            "import",
            "Validate chemistry and optionally commit it to MySQL.",
        ),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument(
            "source",
            nargs="?",
            type=Path,
            default=DEFAULT_WORKBOOK,
        )
        command.add_argument("--json", action="store_true")
        command.add_argument("--report", type=Path)
        if name == "import":
            command.add_argument("--commit", action="store_true")
            command.add_argument("--database-url")
            command.add_argument("--mysql-login-path")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        supplement = parse_chemistry(args.source)
        result = supplement.report()
        result.update(
            {
                "mode": args.command,
                "committed": False,
            }
        )
        if args.command == "validate":
            return _emit(args, result)
        if not args.commit:
            return _emit(args, result)

        engine = create_engine(
            database_url(args.database_url, args.mysql_login_path),
            pool_pre_ping=True,
        )
        try:
            committed = ChemistryImporter(engine).commit(supplement)
        finally:
            engine.dispose()
        result.update(
            committed,
        )
        result.update(
            {
                "mode": "committed",
                "committed": True,
                "import_batch_id": committed["batch_id"],
            }
        )
        return _emit(args, result)
    except (
        ChemistrySourceError,
        DuplicateChemistryBatchError,
        ChemistryImportError,
        DatabaseConfigurationError,
        SQLAlchemyError,
    ) as exc:
        result = {
            "mode": "chemistry_import",
            "committed": False,
            "error": str(exc),
        }
        if args.report:
            _write_report(args.report, result)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"Chemistry import failed: {exc}", file=sys.stderr)
        return 1


def _emit(args: argparse.Namespace, result: dict) -> int:
    if args.report:
        _write_report(args.report, result)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Source: {result['source_file']}")
        print(f"Rows: {result['total_rows']:,}")
        print(
            "Structures: "
            f"{result['valid_structures']:,} valid, "
            f"{result['invalid_structures']:,} invalid, "
            f"{result['unsupported_structures']:,} without SMILES"
        )
        if result.get("committed"):
            print(f"Committed chemistry batch: {result['import_batch_id']}")
        elif result["mode"] == "import":
            print("Dry run only; no database changes were made.")
    return 0


def _write_report(path: Path, result: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    raise SystemExit(main())

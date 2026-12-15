#!/usr/bin/env python3
"""Print Cello plate labels from a text file containing one plate ID per line.

Example:
    python3 tools/printPlateLabels.py tools/plates.txt

Use --dry-run to validate the file without submitting a CUPS print job.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import List, Optional, Sequence

#os.system("lp -h ipp.sys.kth.se:631 -d HD-ZD421t  /tmp/file.txt")

DEFAULT_CUPS_SERVER = "ipp.sys.kth.se:631"
DEFAULT_PRINTER = "HD-ZD421t"
PLATE_ID_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9._-]*$")


class PrintJobError(RuntimeError):
    """Raised when a CUPS print job cannot be submitted."""


def normalize_plate_id(plate_id: str) -> str:
    """Normalize and validate a plate ID before inserting it into ZPL."""
    normalized = plate_id.strip().upper()
    if not normalized:
        raise ValueError("plate ID cannot be empty")
    if not PLATE_ID_PATTERN.fullmatch(normalized):
        raise ValueError(
            f"invalid plate ID {plate_id!r}; expected letters, digits, '.', '_' or '-'"
        )
    return normalized


def read_plate_ids(input_file: Path) -> List[str]:
    """Read non-empty plate IDs from input_file, preserving file order."""
    plate_ids = []
    with input_file.open("r", encoding="utf-8-sig") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            try:
                plate_ids.append(normalize_plate_id(line))
            except ValueError as exc:
                raise ValueError(f"{input_file}:{line_number}: {exc}") from exc

    if not plate_ids:
        raise ValueError(f"{input_file}: no plate IDs found")
    return plate_ids


def plate_label_zpl(plate_id: str) -> str:
    """Build the same ZPL label used by backend.application.doPrintPlate."""
    normalized = normalize_plate_id(plate_id)
    return f"""^XA
^MD5
^PR1
^MMT
^CFA,20
^BY2,3,43
^A0,25,20
^FO230,20^FD{normalized}^FS
^FT330,55^BCN,,N,N
^FD>:P>{normalized}^FS
^XZ
"""


def print_plate_labels(
    plate_ids: Sequence[str],
    printer: str = DEFAULT_PRINTER,
    server: Optional[str] = DEFAULT_CUPS_SERVER,
) -> int:
    """Submit all plate labels as one CUPS job and return the label count."""
    labels = [plate_label_zpl(plate_id) for plate_id in plate_ids]
    if not labels:
        raise ValueError("at least one plate ID is required")

    command = ["lp"]
    if server:
        command.extend(["-h", server])
    command.extend(["-d", printer, "-t", "CIMS labels"])

    try:
        subprocess.run(
            command,
            input="".join(labels),
            text=True,
            check=True,
        )
    except FileNotFoundError as exc:
        raise PrintJobError("cannot submit labels: the 'lp' command was not found") from exc
    except subprocess.CalledProcessError as exc:
        raise PrintJobError(
            f"cannot submit labels: 'lp' exited with status {exc.returncode}"
        ) from exc

    return len(labels)


def doPrintPlate(
    sPlate: str,
    printer: str = DEFAULT_PRINTER,
    server: Optional[str] = DEFAULT_CUPS_SERVER,
) -> int:
    """Print one plate label, retaining the backend helper's public function."""
    return print_plate_labels([sPlate], printer=printer, server=server)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Print one Cello plate label for each ID in a text file."
    )
    parser.add_argument("input_file", type=Path, help="text file with one plate ID per line")
    parser.add_argument(
        "-p",
        "--printer",
        default=DEFAULT_PRINTER,
        help=f"CUPS printer/queue name (default: {DEFAULT_PRINTER})",
    )
    parser.add_argument(
        "-s",
        "--server",
        default=DEFAULT_CUPS_SERVER,
        help=f"CUPS server and optional port (default: {DEFAULT_CUPS_SERVER})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validate the input file without submitting a print job",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)

    try:
        plate_ids = read_plate_ids(args.input_file)
        if args.dry_run:
            print(
                f"Validated {len(plate_ids)} plate label(s) in "
                f"{args.input_file}; no print job was submitted."
            )
            return 0

        count = print_plate_labels(
            plate_ids,
            printer=args.printer,
            server=args.server,
        )
    except (OSError, UnicodeError, ValueError, PrintJobError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(
        f"Submitted {count} plate label(s) to {args.printer} "
        f"via {args.server}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

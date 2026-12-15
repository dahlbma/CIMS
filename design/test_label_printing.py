#!/usr/bin/env python3
"""Test the CIMS bottle and sub-location labels with hard-coded samples.

Examples:
    python3 design/test_label_printing.py --dry-run
    python3 design/test_label_printing.py --output /tmp/cims-labels.zpl
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


DEFAULT_CUPS_SERVER = "ipp.sys.kth.se:631"
DEFAULT_PRINTER = "HD-ZD421t"
BARCODE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9._-]*$")


class PrintJobError(RuntimeError):
    """Raised when a CUPS print job cannot be submitted."""


@dataclass(frozen=True)
class LabelData:
    kind: str
    barcode: str
    short_text: str


TEST_LABELS = (
    LabelData(
        kind="BOTTLE",
        barcode="B00040",
        short_text="C7H6N2",
    ),
    LabelData(
        kind="SUBLOCATION",
        barcode="SL30881",
        short_text="L02|34c",
    ),
)


def normalize_barcode(barcode: str) -> str:
    normalized = barcode.strip().upper()
    if not normalized:
        raise ValueError("barcode cannot be empty")
    if not BARCODE_PATTERN.fullmatch(normalized):
        raise ValueError(
            f"invalid barcode {barcode!r}; expected letters, digits, "
            "'.', '_' or '-'"
        )
    return normalized


def _zpl_field_value(value: str) -> str:
    value = re.sub(r"\s+", " ", value).strip()
    if not value:
        raise ValueError("ZPL text cannot be empty")
    encoded: list[str] = []
    for byte in value.encode("utf-8"):
        if 0x20 <= byte <= 0x7E and byte not in (ord("^"), ord("~"), ord("_")):
            encoded.append(chr(byte))
        else:
            encoded.append(f"_{byte:02X}")
    return "".join(encoded)


def label_zpl(label: LabelData) -> str:
    barcode = _zpl_field_value(normalize_barcode(label.barcode))
    short_text = _zpl_field_value(label.short_text)
    return f"""^XA
^MD5
^PR1
^MMT
^CI28
^CFA,20
^BY2,3,43
^A0,25,20
^FO15,40^FH_^FD{short_text}^FS
^FT15,125^BCN,,N,N
^FH_^FD>:P>{barcode}^FS
^FO15,138^A0N,18,18^FH_^FD{barcode}^FS
^XZ
"""


def print_labels(
    labels: Sequence[LabelData],
    printer: str = DEFAULT_PRINTER,
    server: str | None = DEFAULT_CUPS_SERVER,
) -> int:
    if not labels:
        raise ValueError("at least one label is required")

    command = ["lp"]
    if server:
        command.extend(["-h", server])
    command.extend(["-d", printer, "-t", "CIMS labels"])
    try:
        subprocess.run(
            command,
            input="".join(label_zpl(label) for label in labels),
            text=True,
            check=True,
        )
    except FileNotFoundError as exc:
        raise PrintJobError(
            "cannot submit labels: the 'lp' command was not found"
        ) from exc
    except subprocess.CalledProcessError as exc:
        raise PrintJobError(
            f"cannot submit labels: 'lp' exited with status "
            f"{exc.returncode}"
        ) from exc
    return len(labels)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate hard-coded CIMS test labels."
    )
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
        help=(
            "CUPS server and optional port "
            f"(default: {DEFAULT_CUPS_SERVER})"
        ),
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="write generated ZPL to this file instead of printing",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="generate and validate labels without submitting a print job",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        labels = TEST_LABELS

        if args.output:
            args.output.write_text(
                "".join(label_zpl(label) for label in labels),
                encoding="utf-8",
            )
            print(f"Wrote {len(labels)} label(s) to {args.output}.")
            return 0
        if args.dry_run:
            print(
                f"Generated {len(labels)} label(s); "
                "no print job was submitted."
            )
            for label in labels:
                print(
                    f"- {label.kind}: barcode={label.barcode} "
                    f"text={label.short_text!r}"
                )
            return 0

        count = print_labels(
            labels,
            printer=args.printer,
            server=args.server,
        )
    except (
        OSError,
        UnicodeError,
        ValueError,
        PrintJobError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(
        f"Submitted {count} label(s) to {args.printer} "
        f"via {args.server}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

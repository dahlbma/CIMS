from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from typing import Literal, Sequence


BARCODE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class LabelPrintError(RuntimeError):
    pass


@dataclass(frozen=True)
class Label:
    kind: Literal["BOTTLE", "SUBLOCATION"]
    barcode: str
    short_text: str


def normalize_barcode(barcode: str) -> str:
    normalized = barcode.strip()
    if not normalized:
        raise ValueError("Barcode cannot be empty.")
    if not BARCODE_PATTERN.fullmatch(normalized):
        raise ValueError(
            f"Invalid barcode {barcode!r}; expected letters, digits, "
            "'.', '_' or '-'."
        )
    return normalized


def normalize_scanned_barcode(barcode: str) -> str:
    normalized = barcode.strip()
    if normalized.startswith("+B") and normalized.endswith("$"):
        unwrapped = normalized[2:-1].strip()
        if unwrapped:
            return unwrapped
    return normalized


def render_label_zpl(label: Label) -> str:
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
^FH_^FD>:{barcode}^FS
^FO15,138^A0N,18,18^FH_^FD{barcode}^FS
^XZ
"""


def print_labels(
    labels: Sequence[Label],
    *,
    printer: str,
    cups_server: str | None,
) -> None:
    if not labels:
        raise ValueError("At least one label is required.")
    printer = printer.strip()
    if not printer:
        raise LabelPrintError("The label printer is not configured.")

    command = ["lp"]
    if cups_server:
        command.extend(["-h", cups_server])
    command.extend(["-d", printer, "-t", "CIMS labels"])
    try:
        subprocess.run(
            command,
            input="".join(render_label_zpl(label) for label in labels),
            text=True,
            capture_output=True,
            check=True,
        )
    except FileNotFoundError as exc:
        raise LabelPrintError(
            "The CIMS label could not be submitted because the 'lp' "
            "command is unavailable."
        ) from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip()
        message = (
            "The CIMS label could not be submitted to the configured "
            f"printer (lp status {exc.returncode})."
        )
        if detail:
            message = f"{message} {detail}"
        raise LabelPrintError(message) from exc
    except OSError as exc:
        raise LabelPrintError(
            "The CIMS label could not be submitted because the 'lp' "
            "command failed to start."
        ) from exc


def _zpl_field_value(value: str) -> str:
    value = re.sub(r"\s+", " ", value).strip()
    if not value:
        raise ValueError("ZPL text cannot be empty.")
    encoded: list[str] = []
    for byte in value.encode("utf-8"):
        if 0x20 <= byte <= 0x7E and byte not in (
            ord("^"),
            ord("~"),
            ord("_"),
        ):
            encoded.append(chr(byte))
        else:
            encoded.append(f"_{byte:02X}")
    return "".join(encoded)

from __future__ import annotations

from subprocess import CalledProcessError

import pytest

from backend.labels import (
    Label,
    LabelPrintError,
    normalize_scanned_barcode,
    print_labels,
    render_label_zpl,
)


def test_label_zpl_contains_barcode_text_and_human_readable_text() -> None:
    zpl = render_label_zpl(
        Label(
            kind="BOTTLE",
            barcode="B00040",
            short_text="C7H6N2",
        )
    )

    assert "^FO15,40^FH_^FDC7H6N2^FS" in zpl
    assert "^FH_^FD>:B00040^FS" in zpl
    assert "^FO15,138^A0N,18,18^FH_^FDB00040^FS" in zpl


def test_label_zpl_preserves_database_barcode_casing() -> None:
    zpl = render_label_zpl(
        Label(
            kind="SUBLOCATION",
            barcode="r1712",
            short_text="Chemistry fridge",
        )
    )

    assert "^FH_^FD>:r1712^FS" in zpl
    assert "P>r1712" not in zpl
    assert "^FO15,138^A0N,18,18^FH_^FDr1712^FS" in zpl


@pytest.mark.parametrize(
    ("scanned", "expected"),
    [
        ("+B100017$", "100017"),
        ("+Br1712$", "r1712"),
        ("100017", "100017"),
        ("r1712", "r1712"),
        (" +Br1712$ ", "r1712"),
        ("+Br1712", "+Br1712"),
        ("r1712$", "r1712$"),
        ("+B$", "+B$"),
    ],
)
def test_normalizes_complete_legacy_barcode_wrappers(
    scanned: str,
    expected: str,
) -> None:
    assert normalize_scanned_barcode(scanned) == expected


def test_print_labels_submits_all_zpl_to_configured_queue(monkeypatch) -> None:
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))

    monkeypatch.setattr("backend.labels.subprocess.run", fake_run)

    print_labels(
        [
            Label("BOTTLE", "B00040", "C7H6N2"),
            Label("SUBLOCATION", "SL30881", "L02|34c"),
        ],
        printer="HD-ZD421t",
        cups_server="ipp.sys.kth.se:631",
    )

    assert calls[0][0] == [
        "lp",
        "-h",
        "ipp.sys.kth.se:631",
        "-d",
        "HD-ZD421t",
        "-t",
        "CIMS labels",
    ]
    assert calls[0][1]["input"].count("^XA") == 2


def test_print_labels_surfaces_cups_failure(monkeypatch) -> None:
    def fake_run(command, **kwargs):
        raise CalledProcessError(
            1,
            command,
            stderr="printer unavailable",
        )

    monkeypatch.setattr("backend.labels.subprocess.run", fake_run)

    with pytest.raises(LabelPrintError, match="printer unavailable"):
        print_labels(
            [Label("BOTTLE", "B00040", "C7H6N2")],
            printer="HD-ZD421t",
            cups_server=None,
        )

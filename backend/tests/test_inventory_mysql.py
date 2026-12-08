from __future__ import annotations

from datetime import date

from backend.importer.mysql import (
    _bottle_discard_reason,
    _bottle_discarded_at,
    _bottle_status,
    _parse_expiry_date,
)
from backend.importer.source import InventoryRow


def _row(**values: str) -> InventoryRow:
    source_values = {
        "Discarded": "",
        "kasserad": "",
    }
    source_values.update(values)
    return InventoryRow(
        row_number=2,
        values=source_values,
        record_kind="BOTTLE",
        bottle_id="B1",
        location_type=None,
        location_type_source=None,
        is_materializable=True,
        placement_block_reason=None,
        is_placeholder_id=False,
        issues=(),
    )


def test_zero_source_expiry_means_no_expiry_date() -> None:
    assert _parse_expiry_date("0") is None


def test_kasserad_marks_bottle_discarded_without_discarded_column() -> None:
    row = _row(kasserad="2026-09-02")

    assert _bottle_status(row, 1, {"USER": {}}) == "DISCARDED"
    assert _bottle_discarded_at(row) == date(2026, 9, 2)
    assert _bottle_discard_reason(row) == "Imported source kasserad date."


def test_transaction_discarded_date_takes_precedence_for_bottle_date() -> None:
    row = _row(
        Discarded="2026-09-03",
        kasserad="2026-09-02",
    )

    assert _bottle_status(row, 1, {"USER": {}}) == "DISCARDED"
    assert _bottle_discarded_at(row) == date(2026, 9, 3)
    assert _bottle_discard_reason(row) == (
        "Imported source Discarded and kasserad dates."
    )

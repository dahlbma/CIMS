from __future__ import annotations

import csv
from pathlib import Path

import pytest

from backend.importer.contracts import EXPECTED_HEADERS
from backend.importer.source import (
    SourceValidationError,
    parse_inventory,
)


REPOSITORY_ROOT = Path(__file__).parents[2]


def _row(**overrides: str) -> dict[str, str]:
    values = {header: "" for header in EXPECTED_HEADERS}
    values.update(
        {
            "Year": "2026",
            "Inventoryid": "1001",
            "Verksamhet": "Scilife",
            "Organisation": "CBCS",
            "Orgid": "727",
            "mapp": "KI Campus Solna",
            "fast": "Scilifelab",
            "building": "95:71 Scilifelab Alpha",
            "floor": "Alfa 5",
            "Room": "A5300",
            "RoomDB": "kikem",
            "Roomid": "3382",
            "Storage": "Fridge|Shelf 1",
            "Storageid": "100",
            "StorageBarcodeId": "SL100",
            "Klaraid": "500",
            "prodnam": "Test compound",
            "Egetnamn": "Test compound",
            "transtyp": "Inventering",
            "transid": "2001",
            "Barcode": "B2001",
            "amount": "10",
            "unit": "g",
            "normalisedamount": "0.01",
            "normalicedunit": "Massa",
            "Supplierid": "1",
            "Supplier": "Supplier",
            "Egenskap": "Organiska ämnen",
        }
    )
    values.update(overrides)
    return values


def _write_csv(
    path: Path,
    rows: list[dict[str, str]],
    headers: tuple[str, ...] = EXPECTED_HEADERS,
) -> Path:
    with path.open("w", encoding="cp1252", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=headers,
            delimiter=";",
            lineterminator="\n",
        )
        writer.writeheader()
        for row in rows:
            writer.writerow({header: row.get(header, "") for header in headers})
    return path


def test_current_export_matches_import_contract() -> None:
    inventory = parse_inventory(
        REPOSITORY_ROOT
        / "import/CBCS-YEARINVENTORY_2026-12-03-123400_2026.csv"
    )
    report = inventory.report()

    assert inventory.has_errors is False
    assert report["header_count"] == 48
    assert report["total_rows"] == 23_054
    assert report["bottle_rows"] == 22_877
    assert report["barcoded_bottles"] == 22_791
    assert report["placeholder_bottles"] == 86
    assert report["source_blank_location_types"] == 730
    assert report["blank_location_types"] == 422
    assert report["deferred_location_types"] == 422
    assert report["materialized_deferred_location_types"] == 382
    assert report["inferred_location_types"] == 308
    assert report["materializable_bottle_rows"] == 22_791
    assert report["blocked_bottle_rows"] == 86
    assert report["blocked_bottle_reasons"] == {
        "bottle_barcode_missing": 86,
    }
    assert report["discarded_bottles"] == 247
    assert report["source_discarded_bottles"] == 247
    assert report["kasserad_bottles"] == 107
    assert report["new_users"] == []
    assert inventory.users.by_code["r1696"] == "Koolmeister, Tobias"
    assert inventory.users.by_code["r1706"] == "Klingegård, Fredrik"
    assert inventory.users.by_code["r7135"] == "Ranty, Emma"
    for code, display_name in {
        "r7480": "Rahul Upadhyay",
        "r7492": "Florian Bonder",
        "r7493": "Salome Lebeau",
        "r7559": "Chloe Bruel",
        "r7560": "Elisa Brabant",
        "r7561": "Solene Deru",
        "r7565": "Sanchali Gadade",
        "r7566": "Ondrej Mucha",
        "r7567": "Oliver Fuller",
    }.items():
        assert inventory.users.by_code[code] == display_name
        assert not display_name.startswith("Temporary users|")
    assert report["user_aliases"] == [
        {
            "code": "r1696",
            "configured_name": "Koolmeister, Tobias",
            "source_names": ["Kolmeister, Tobias"],
        },
        {
            "code": "r1719",
            "configured_name": "Scobie",
            "source_names": ["Scobie, Martin"],
        }
    ]


def test_requires_exact_header_order(tmp_path: Path) -> None:
    path = _write_csv(
        tmp_path / "inventory.csv",
        [_row()],
        headers=EXPECTED_HEADERS[:-1],
    )

    with pytest.raises(SourceValidationError) as exc_info:
        parse_inventory(path, tmp_path / "users.txt")

    assert exc_info.value.issues[0].code == "header_mismatch"


def test_decodes_cp1252_and_stages_bottle_without_barcode(
    tmp_path: Path,
) -> None:
    path = _write_csv(
        tmp_path / "inventory.csv",
        [
            _row(
                prodnam="Testlösning",
                Egetnamn="TESTLÖSNING",
                Barcode="",
                Egenskap="Kyl",
            )
        ],
    )

    inventory = parse_inventory(path, tmp_path / "users.txt")
    row = inventory.rows[0]

    assert inventory.has_errors is False
    assert row.value("prodnam") == "Testlösning"
    assert row.bottle_id == "TMP-2001"
    assert row.is_placeholder_id is True
    assert row.is_materializable is False
    assert row.placement_block_reason == "bottle_barcode_missing"
    assert row.location_type == "FRIDGE"
    assert {issue.code for issue in row.warnings} == {
        "placeholder_bottle_id"
    }


def test_reports_blank_and_unknown_location_types_as_warnings(
    tmp_path: Path,
) -> None:
    path = _write_csv(
        tmp_path / "inventory.csv",
        [
            _row(Inventoryid="1001", transid="2001", Barcode="B1", Egenskap=""),
            _row(
                Inventoryid="1002",
                transid="2002",
                Barcode="B2",
                Egenskap="Future category",
            ),
        ],
    )

    inventory = parse_inventory(path, tmp_path / "users.txt")

    assert inventory.has_errors is False
    assert inventory.rows[0].location_type is None
    assert inventory.rows[0].warnings[0].code == "blank_location_type"
    assert inventory.rows[1].location_type is None
    assert inventory.rows[1].warnings[0].code == "unknown_location_type"


def test_infers_blank_location_type_from_unambiguous_sub_location(
    tmp_path: Path,
) -> None:
    path = _write_csv(
        tmp_path / "inventory.csv",
        [
            _row(
                Inventoryid="1001",
                transid="2001",
                Barcode="B1",
                Egenskap="Kyl",
            ),
            _row(
                Inventoryid="1002",
                transid="2002",
                Barcode="B2",
                Egenskap="",
            ),
        ],
    )

    inventory = parse_inventory(path, tmp_path / "users.txt")

    assert inventory.rows[0].location_type == "FRIDGE"
    assert inventory.rows[1].location_type == "FRIDGE"
    assert (
        inventory.rows[1].location_type_source
        == "INFERRED_FROM_SUB_LOCATION"
    )
    assert inventory.rows[1].is_materializable is True
    assert {
        issue.code for issue in inventory.rows[1].warnings
    } == {"location_type_inferred_from_sub_location"}


def test_allows_one_compound_to_have_bottle_specific_types(
    tmp_path: Path,
) -> None:
    path = _write_csv(
        tmp_path / "inventory.csv",
        [
            _row(
                Inventoryid="1001",
                transid="2001",
                Barcode="B1",
                Storageid="100",
                StorageBarcodeId="SL100",
                Egenskap="Kyl",
            ),
            _row(
                Inventoryid="1002",
                transid="2002",
                Barcode="B2",
                Storageid="101",
                Storage="Freezer|Shelf 1",
                StorageBarcodeId="SL101",
                Egenskap="Frys -40",
            ),
        ],
    )

    inventory = parse_inventory(path, tmp_path / "users.txt")

    assert inventory.has_errors is False
    assert {row.value("Klaraid") for row in inventory.rows} == {"500"}
    assert {row.location_type for row in inventory.rows} == {
        "FRIDGE",
        "FREEZER",
    }


def test_materializes_bottles_at_mixed_physical_sub_location(
    tmp_path: Path,
) -> None:
    path = _write_csv(
        tmp_path / "inventory.csv",
        [
            _row(
                Inventoryid="1001",
                transid="2001",
                Barcode="B1",
                Egenskap="Organiska ämnen",
            ),
            _row(
                Inventoryid="1002",
                transid="2002",
                Barcode="B2",
                Egenskap="Kyl",
            ),
            _row(
                Inventoryid="1003",
                transid="2003",
                Barcode="B3",
                Egenskap="",
            ),
        ],
    )

    inventory = parse_inventory(path, tmp_path / "users.txt")

    assert all(row.is_materializable for row in inventory.rows)
    assert [row.location_type for row in inventory.rows] == [
        "ORGANIC_COMPOUNDS",
        "FRIDGE",
        None,
    ]
    assert inventory.report()["blocked_bottle_rows"] == 0


def test_materializes_unclassified_bottle_at_user_sub_location(
    tmp_path: Path,
) -> None:
    path = _write_csv(
        tmp_path / "inventory.csv",
        [
            _row(
                Room="Test Person",
                RoomBarcodeId="r100",
                floor="Users CIMS",
                Storage="",
                Storageid="",
                StorageBarcodeId="",
                Egenskap="",
            )
        ],
    )

    inventory = parse_inventory(path, tmp_path / "users.txt")
    row = inventory.rows[0]

    assert row.location_type is None
    assert row.is_materializable is True
    assert row.placement_block_reason is None


def test_invalid_destination_id_remains_a_validation_error(
    tmp_path: Path,
) -> None:
    path = _write_csv(
        tmp_path / "inventory.csv",
        [
            _row(
                Roomid="not-an-id",
                Storage="",
                Storageid="",
                StorageBarcodeId="",
            )
        ],
    )

    inventory = parse_inventory(path, tmp_path / "users.txt")

    assert inventory.has_errors is True
    assert "roomid_invalid" in {
        issue.code for issue in inventory.issues
    }


def test_resolves_new_users_and_reports_configured_aliases(
    tmp_path: Path,
) -> None:
    path = _write_csv(
        tmp_path / "inventory.csv",
        [
            _row(
                Inventoryid="1001",
                Room="Existing CSV Name",
                Roomid="9001",
                RoomBarcodeId="r100",
                floor="Users CIMS",
                Storage="",
                Storageid="",
                StorageBarcodeId="",
                transid="2001",
                Barcode="B1",
            ),
            _row(
                Inventoryid="1002",
                Klaraid="501",
                Room="New Person",
                Roomid="9002",
                RoomBarcodeId="r200",
                floor="Users CIMS",
                Storage="",
                Storageid="",
                StorageBarcodeId="",
                transid="2002",
                Barcode="B2",
            ),
        ],
    )
    users = tmp_path / "users.txt"
    users.write_text("r100;Configured Name\n", encoding="utf-8")

    inventory = parse_inventory(path, users)

    assert inventory.users.by_code == {
        "r100": "Configured Name",
        "r200": "New Person",
    }
    assert inventory.users.new_codes == ("r200",)
    assert inventory.users.aliases == (
        ("r100", "Configured Name", ("Existing CSV Name",)),
    )
    assert inventory.has_errors is False


def test_strips_temporary_user_prefix_for_new_user(
    tmp_path: Path,
) -> None:
    path = _write_csv(
        tmp_path / "inventory.csv",
        [
            _row(
                Storage="Temporary users|Alex Example",
                Storageid="1000",
                StorageBarcodeId="r900",
                floor="Alfa 5",
                Room="A5300",
                RoomBarcodeId="r6443",
            )
        ],
    )

    inventory = parse_inventory(path, tmp_path / "missing-users.txt")

    assert inventory.users.by_code["r900"] == "Alex Example"
    assert inventory.users.new_codes == ("r900",)

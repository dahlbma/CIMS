from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook

from backend.chemistry.contracts import EXPECTED_HEADERS
from backend.chemistry.source import (
    ChemistrySourceError,
    parse_chemistry,
    parse_smiles,
)


REPOSITORY_ROOT = Path(__file__).parents[2]


def _write_workbook(
    path: Path,
    rows: list[dict[str, object]],
) -> Path:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(EXPECTED_HEADERS)
    for values in rows:
        sheet.append([values.get(header) for header in EXPECTED_HEADERS])
    workbook.save(path)
    workbook.close()
    return path


def test_current_workbook_matches_chemistry_profile() -> None:
    supplement = parse_chemistry(
        REPOSITORY_ROOT / "import/KLARA_2026-11-24_1023.xlsx"
    )
    report = supplement.report()

    assert report["total_rows"] == 22_765
    assert report["compound_rows"] == 14_384
    assert report["valid_structures"] == 12_822
    assert report["invalid_structures"] == 82
    assert report["unsupported_structures"] == 1_480
    assert report["cxsmiles_trimmed"] == 21
    assert report["molecular_weight_rows"] == 12_903
    assert report["ec_number_rows"] == 6_949


def test_normalizes_valid_smiles_and_recovers_cxsmiles(
    tmp_path: Path,
) -> None:
    path = _write_workbook(
        tmp_path / "chemistry.xlsx",
        [
            {
                "Produkt": "Ethanol",
                "KLARA id": 1,
                "Smiles": "OCC",
                "Molekylvikt": 46.069,
                "EG-nummer": "200-578-6",
            },
            {
                "Produkt": "CX example",
                "KLARA id": 2,
                "Smiles": "C1CCCCC1 |bad|",
            },
        ],
    )

    supplement = parse_chemistry(path)
    records = {record.cims_id: record for record in supplement.records}

    assert records[1].source_smiles == "OCC"
    assert records[1].canonical_smiles == "CCO"
    assert records[1].inchikey == "LFQSCWFLJHTTHZ-UHFFFAOYSA-N"
    assert records[1].fingerprint_blob
    assert records[1].molecular_formula == "C2H6O"
    assert records[1].monoisotopic_mass == Decimal("46.041864812")
    assert records[2].cxsmiles_trimmed is True
    assert records[2].canonical_smiles == "C1CCCCC1"
    assert records[2].molecular_formula == "C6H12"


def test_preserves_invalid_and_blank_source_states(
    tmp_path: Path,
) -> None:
    path = _write_workbook(
        tmp_path / "chemistry.xlsx",
        [
            {
                "Produkt": "Invalid",
                "KLARA id": 1,
                "Smiles": "[not-smiles",
            },
            {
                "Produkt": "No structure",
                "KLARA id": 2,
                "Smiles": None,
            },
        ],
    )

    supplement = parse_chemistry(path)

    assert supplement.records[0].parse_status == "INVALID"
    assert supplement.records[0].source_smiles == "[not-smiles"
    assert supplement.records[0].molecular_formula is None
    assert supplement.records[1].parse_status == "UNSUPPORTED"
    assert supplement.records[1].source_smiles is None
    assert supplement.records[1].canonical_smiles is None
    assert supplement.records[1].molecular_formula is None


def test_rejects_conflicting_repeat_values(tmp_path: Path) -> None:
    path = _write_workbook(
        tmp_path / "chemistry.xlsx",
        [
            {"KLARA id": 1, "Smiles": "CCO"},
            {"KLARA id": 1, "Smiles": "COC"},
        ],
    )

    with pytest.raises(ChemistrySourceError, match="conflicting smiles"):
        parse_chemistry(path)


def test_parse_smiles_reports_public_result_shape() -> None:
    result = parse_smiles("CCO")

    assert result["parse_status"] == "VALID"
    assert result["canonical_smiles"] == "CCO"
    assert result["inchikey"]
    assert result["molecular_formula"] == "C2H6O"
    assert result["molecular_weight"] == Decimal("46.069000")
    assert result["monoisotopic_mass"] == Decimal("46.041864812")

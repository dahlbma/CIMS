from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Mapping, Sequence

from openpyxl import load_workbook
from rdkit import Chem, rdBase
from rdkit.Chem import Descriptors, rdFingerprintGenerator, rdMolDescriptors

from .contracts import EXPECTED_HEADERS


FINGERPRINT_ALGORITHM = "Morgan radius=2"
FINGERPRINT_BITS = 2_048


class ChemistrySourceError(RuntimeError):
    def __init__(self, message: str, issues: Sequence[str] = ()) -> None:
        super().__init__(message)
        self.issues = tuple(issues)


@dataclass(frozen=True)
class ChemistryRecord:
    cims_id: int
    source_name: str | None
    source_smiles: str | None
    canonical_smiles: str | None
    inchi: str | None
    inchikey: str | None
    fingerprint_blob: bytes | None
    molecular_weight: Decimal | None
    ec_number: str | None
    parse_status: str
    parse_error: str | None
    source_row_count: int
    source_row_numbers: tuple[int, ...]
    cxsmiles_trimmed: bool
    molecular_formula: str | None = None
    monoisotopic_mass: Decimal | None = None


@dataclass(frozen=True)
class ChemistrySupplement:
    source_path: Path
    file_sha256: str
    sheet_name: str
    headers: tuple[str, ...]
    total_rows: int
    records: tuple[ChemistryRecord, ...]
    issues: tuple[str, ...]

    def report(self) -> dict[str, Any]:
        status_counts = Counter(record.parse_status for record in self.records)
        return {
            "source_file": str(self.source_path),
            "sha256": self.file_sha256,
            "sheet_name": self.sheet_name,
            "header_count": len(self.headers),
            "total_rows": self.total_rows,
            "compound_rows": len(self.records),
            "valid_structures": status_counts["VALID"],
            "invalid_structures": status_counts["INVALID"],
            "unsupported_structures": status_counts["UNSUPPORTED"],
            "cxsmiles_trimmed": sum(
                record.cxsmiles_trimmed for record in self.records
            ),
            "molecular_weight_rows": sum(
                record.molecular_weight is not None
                for record in self.records
            ),
            "ec_number_rows": sum(
                record.ec_number is not None for record in self.records
            ),
            "issues": list(self.issues),
        }


def parse_chemistry(
    source_path: str | Path,
) -> ChemistrySupplement:
    source = Path(source_path)
    if not source.is_file():
        raise FileNotFoundError(f"Chemistry workbook not found: {source}")

    workbook = load_workbook(
        source,
        read_only=True,
        data_only=True,
    )
    try:
        if len(workbook.sheetnames) != 1:
            raise ChemistrySourceError(
                "Chemistry workbook must contain exactly one sheet.",
                [f"Received sheets: {workbook.sheetnames!r}."],
            )
        sheet = workbook[workbook.sheetnames[0]]
        rows = sheet.iter_rows(values_only=True)
        headers = tuple(str(value) if value is not None else "" for value in next(rows))
        if headers != EXPECTED_HEADERS:
            raise ChemistrySourceError(
                "Chemistry headers do not match the 22-column contract.",
                [
                    f"Missing: {[h for h in EXPECTED_HEADERS if h not in headers]!r}.",
                    f"Extra: {[h for h in headers if h not in EXPECTED_HEADERS]!r}.",
                ],
            )

        grouped: dict[int, list[tuple[int, Mapping[str, object]]]] = (
            defaultdict(list)
        )
        total_rows = 0
        for row_number, values in enumerate(rows, start=2):
            total_rows += 1
            row = dict(zip(headers, values, strict=True))
            raw_id = row.get("KLARA id")
            if raw_id in (None, ""):
                continue
            try:
                cims_id = int(raw_id)
            except (TypeError, ValueError) as exc:
                raise ChemistrySourceError(
                    f"Invalid KLARA id on workbook row {row_number}."
                ) from exc
            grouped[cims_id].append((row_number, row))
    finally:
        workbook.close()

    issues: list[str] = []
    records = [
        _record_from_rows(cims_id, rows, issues)
        for cims_id, rows in sorted(grouped.items())
    ]
    file_sha256 = hashlib.sha256(source.read_bytes()).hexdigest()
    return ChemistrySupplement(
        source_path=source.resolve(),
        file_sha256=file_sha256,
        sheet_name=sheet.title,
        headers=headers,
        total_rows=total_rows,
        records=tuple(records),
        issues=tuple(issues),
    )


def _record_from_rows(
    cims_id: int,
    rows: Sequence[tuple[int, Mapping[str, object]]],
    issues: list[str],
) -> ChemistryRecord:
    fields = {
        "name": {
            _text(row.get("Produkt")) for _, row in rows if _text(row.get("Produkt"))
        },
        "smiles": {
            _text(row.get("Smiles")) for _, row in rows if _text(row.get("Smiles"))
        },
        "molecular_weight": {
            str(row.get("Molekylvikt"))
            for _, row in rows
            if row.get("Molekylvikt") not in (None, "")
        },
        "ec_number": {
            _text(row.get("EG-nummer"))
            for _, row in rows
            if _text(row.get("EG-nummer"))
        },
    }
    for field, values in fields.items():
        if len(values) > 1:
            raise ChemistrySourceError(
                f"KLARA id {cims_id} has conflicting {field} values."
            )

    source_name = next(iter(fields["name"]), None)
    source_smiles = next(iter(fields["smiles"]), None)
    ec_number = next(iter(fields["ec_number"]), None)
    molecular_weight = _decimal(next(iter(fields["molecular_weight"]), None))
    parsed = parse_structure_smiles(source_smiles)
    if parsed.parse_status != "VALID" and source_smiles:
        issues.append(
            f"KLARA id {cims_id} structure is {parsed.parse_status}: "
            f"{source_smiles!r}."
        )
    return ChemistryRecord(
        cims_id=cims_id,
        source_name=source_name,
        source_smiles=source_smiles,
        canonical_smiles=parsed.canonical_smiles,
        inchi=parsed.inchi,
        inchikey=parsed.inchikey,
        fingerprint_blob=parsed.fingerprint_blob,
        molecular_formula=parsed.molecular_formula,
        monoisotopic_mass=parsed.monoisotopic_mass,
        molecular_weight=molecular_weight,
        ec_number=ec_number,
        parse_status=parsed.parse_status,
        parse_error=parsed.parse_error,
        source_row_count=len(rows),
        source_row_numbers=tuple(row_number for row_number, _ in rows),
        cxsmiles_trimmed=parsed.cxsmiles_trimmed,
    )


@dataclass(frozen=True)
class ParsedSmiles:
    canonical_smiles: str | None
    inchi: str | None
    inchikey: str | None
    molecular_formula: str | None
    molecular_weight: Decimal | None
    monoisotopic_mass: Decimal | None
    fingerprint_blob: bytes | None
    parse_status: str
    parse_error: str | None
    cxsmiles_trimmed: bool


def parse_smiles(source_smiles: str | None) -> dict[str, Any]:
    parsed = parse_structure_smiles(source_smiles)
    return {
        "canonical_smiles": parsed.canonical_smiles,
        "inchi": parsed.inchi,
        "inchikey": parsed.inchikey,
        "molecular_formula": parsed.molecular_formula,
        "molecular_weight": parsed.molecular_weight,
        "monoisotopic_mass": parsed.monoisotopic_mass,
        "parse_status": parsed.parse_status,
        "parse_error": parsed.parse_error,
        "cxsmiles_trimmed": parsed.cxsmiles_trimmed,
    }


def parse_structure_smiles(source_smiles: str | None) -> ParsedSmiles:
    if source_smiles is None or not source_smiles.strip():
        return ParsedSmiles(
            canonical_smiles=None,
            inchi=None,
            inchikey=None,
            molecular_formula=None,
            molecular_weight=None,
            monoisotopic_mass=None,
            fingerprint_blob=None,
            parse_status="UNSUPPORTED",
            parse_error="No source SMILES value was supplied.",
            cxsmiles_trimmed=False,
        )

    parsed_value = source_smiles.strip()
    with rdBase.BlockLogs():
        mol = Chem.MolFromSmiles(parsed_value)
        cxsmiles_trimmed = False
        if mol is None and " |" in parsed_value:
            parsed_value = parsed_value.split(" |", 1)[0].strip()
            mol = Chem.MolFromSmiles(parsed_value)
            cxsmiles_trimmed = mol is not None

        if mol is None:
            return ParsedSmiles(
                canonical_smiles=None,
                inchi=None,
                inchikey=None,
                molecular_formula=None,
                molecular_weight=None,
                monoisotopic_mass=None,
                fingerprint_blob=None,
                parse_status="INVALID",
                parse_error="RDKit could not parse the supplied SMILES value.",
                cxsmiles_trimmed=False,
            )

        canonical_smiles = Chem.MolToSmiles(
            mol,
            canonical=True,
            isomericSmiles=True,
        )
        try:
            inchi = Chem.MolToInchi(mol)
            inchikey = Chem.MolToInchiKey(mol)
        except (RuntimeError, ValueError):
            inchi = None
            inchikey = None
        fingerprint = rdFingerprintGenerator.GetMorganGenerator(
            radius=2,
            fpSize=FINGERPRINT_BITS,
        ).GetFingerprint(mol)
        return ParsedSmiles(
            canonical_smiles=canonical_smiles,
            inchi=inchi or None,
            inchikey=inchikey or None,
            molecular_formula=rdMolDescriptors.CalcMolFormula(mol),
            molecular_weight=_rounded_decimal(Descriptors.MolWt(mol), 6),
            monoisotopic_mass=_rounded_decimal(
                rdMolDescriptors.CalcExactMolWt(mol),
                9,
            ),
            fingerprint_blob=bytes(fingerprint.ToBinary()),
            parse_status="VALID",
            parse_error=None,
            cxsmiles_trimmed=cxsmiles_trimmed,
        )


def _text(value: object) -> str | None:
    if value is None:
        return None
    result = str(value).strip()
    return result or None


def _rounded_decimal(value: float, places: int) -> Decimal:
    quantum = Decimal(1).scaleb(-places)
    return Decimal(str(value)).quantize(quantum)


def _decimal(value: str | None) -> Decimal | None:
    if value is None:
        return None
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise ChemistrySourceError(
            f"Invalid molecular weight value: {value!r}."
        ) from exc
    if not result.is_finite():
        raise ChemistrySourceError(
            f"Molecular weight must be finite: {value!r}."
        )
    return result

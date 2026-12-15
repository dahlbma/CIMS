from __future__ import annotations

import json
from typing import Any

from sqlalchemy import Numeric, bindparam, text
from sqlalchemy.engine import Connection, Engine

from .source import (
    ChemistryRecord,
    FINGERPRINT_ALGORITHM,
    FINGERPRINT_BITS,
    ChemistrySupplement,
)


class ChemistryImportError(RuntimeError):
    pass


class DuplicateChemistryBatchError(ChemistryImportError):
    pass


class ChemistryImporter:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def commit(self, supplement: ChemistrySupplement) -> dict[str, Any]:
        with self.engine.begin() as connection:
            self._verify_schema(connection)
            batch_id = self._insert_batch(connection, supplement)
            cims_ids = set(
                connection.execute(text("SELECT cims_id FROM compound")).scalars()
            )
            matched = [
                record
                for record in supplement.records
                if record.cims_id in cims_ids
            ]
            workbook_only = [
                record.cims_id
                for record in supplement.records
                if record.cims_id not in cims_ids
            ]
            missing_from_workbook = sorted(cims_ids - {
                record.cims_id for record in supplement.records
            })

            for record in matched:
                self._upsert_compound(connection, record)
                self._upsert_structure(connection, record)

            summary = supplement.report()
            summary.update(
                {
                    "matched_compounds": len(matched),
                    "workbook_only_compound_ids": workbook_only,
                    "missing_from_workbook_compounds": len(
                        missing_from_workbook
                    ),
                    "missing_from_workbook_sample": missing_from_workbook[:100],
                    "valid_matched_structures": sum(
                        record.parse_status == "VALID"
                        for record in matched
                    ),
                    "invalid_matched_structures": sum(
                        record.parse_status == "INVALID"
                        for record in matched
                    ),
                    "unsupported_matched_structures": sum(
                        record.parse_status == "UNSUPPORTED"
                        for record in matched
                    ),
                }
            )
            connection.execute(
                text(
                    """
                    UPDATE import_batches
                    SET
                        status = 'IMPORTED',
                        completed_at = CURRENT_TIMESTAMP,
                        summary = CAST(:summary AS JSON)
                    WHERE id = :batch_id
                    """
                ),
                {
                    "batch_id": batch_id,
                    "summary": json.dumps(
                        summary,
                        ensure_ascii=False,
                        separators=(",", ":"),
                    ),
                },
            )
            return {"batch_id": batch_id, **summary}

    def _verify_schema(self, connection: Connection) -> None:
        tables = set(
            connection.execute(
                text(
                    """
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = DATABASE()
                      AND table_type = 'BASE TABLE'
                    """
                )
            ).scalars()
        )
        required = {"compound", "compound_structures", "import_batches"}
        missing = sorted(required - tables)
        if missing:
            raise ChemistryImportError(
                "Chemistry schema is incomplete; missing tables: "
                + ", ".join(missing)
            )

    def _insert_batch(
        self,
        connection: Connection,
        supplement: ChemistrySupplement,
    ) -> int:
        existing = connection.execute(
            text(
                """
                SELECT id, status
                FROM import_batches
                WHERE file_sha256 = :file_sha256
                """
            ),
            {"file_sha256": supplement.file_sha256},
        ).mappings().first()
        if existing:
            raise DuplicateChemistryBatchError(
                f"{supplement.source_path.name} was already processed as "
                f"chemistry batch {existing['id']} "
                f"(status={existing['status']})."
            )
        report = supplement.report()
        result = connection.execute(
            text(
                """
                INSERT INTO import_batches (
                    source_file_name,
                    source_file_type,
                    file_sha256,
                    source_year,
                    status,
                    total_rows,
                    valid_rows,
                    warning_rows,
                    error_rows,
                    started_at,
                    summary
                ) VALUES (
                    :source_file_name,
                    'XLSX',
                    :file_sha256,
                    NULL,
                    'VALIDATING',
                    :total_rows,
                    :valid_rows,
                    :warning_rows,
                    0,
                    CURRENT_TIMESTAMP,
                    CAST(:summary AS JSON)
                )
                """
            ),
            {
                "source_file_name": supplement.source_path.name,
                "file_sha256": supplement.file_sha256,
                "total_rows": report["total_rows"],
                "valid_rows": report["valid_structures"],
                "warning_rows": (
                    report["invalid_structures"]
                    + report["unsupported_structures"]
                ),
                "summary": json.dumps(
                    report,
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            },
        )
        return int(result.lastrowid)

    def _upsert_compound(
        self,
        connection: Connection,
        record: ChemistryRecord,
    ) -> None:
        statement = text(
            """
                UPDATE compound
                SET
                    molecular_formula = :molecular_formula,
                    monoisotopic_mass = :monoisotopic_mass,
                    molecular_weight = COALESCE(
                        :molecular_weight, molecular_weight
                    ),
                    ec_number = COALESCE(:ec_number, ec_number)
                WHERE cims_id = :cims_id
            """
        ).bindparams(
            bindparam("molecular_weight", type_=Numeric(18, 6)),
            bindparam("monoisotopic_mass", type_=Numeric(18, 9)),
        )
        connection.execute(
            statement,
            {
                "cims_id": record.cims_id,
                "molecular_formula": record.molecular_formula,
                "monoisotopic_mass": record.monoisotopic_mass,
                "molecular_weight": record.molecular_weight,
                "ec_number": record.ec_number,
            },
        )

    def _upsert_structure(
        self,
        connection: Connection,
        record: ChemistryRecord,
    ) -> None:
        connection.execute(
            text(
                """
                INSERT INTO compound_structures (
                    cims_id,
                    source_smiles,
                    canonical_smiles,
                    inchi,
                    inchikey,
                    fingerprint_algorithm,
                    fingerprint_bits,
                    fingerprint_blob,
                    parse_status,
                    parse_error
                ) VALUES (
                    :cims_id,
                    :source_smiles,
                    :canonical_smiles,
                    :inchi,
                    :inchikey,
                    :fingerprint_algorithm,
                    :fingerprint_bits,
                    :fingerprint_blob,
                    :parse_status,
                    :parse_error
                )
                ON DUPLICATE KEY UPDATE
                    source_smiles = VALUES(source_smiles),
                    canonical_smiles = VALUES(canonical_smiles),
                    inchi = VALUES(inchi),
                    inchikey = VALUES(inchikey),
                    fingerprint_algorithm = VALUES(fingerprint_algorithm),
                    fingerprint_bits = VALUES(fingerprint_bits),
                    fingerprint_blob = VALUES(fingerprint_blob),
                    parse_status = VALUES(parse_status),
                    parse_error = VALUES(parse_error)
                """
            ),
            {
                "cims_id": record.cims_id,
                "source_smiles": record.source_smiles,
                "canonical_smiles": record.canonical_smiles,
                "inchi": record.inchi,
                "inchikey": record.inchikey,
                "fingerprint_algorithm": (
                    FINGERPRINT_ALGORITHM
                    if record.fingerprint_blob is not None
                    else None
                ),
                "fingerprint_bits": (
                    FINGERPRINT_BITS
                    if record.fingerprint_blob is not None
                    else None
                ),
                "fingerprint_blob": record.fingerprint_blob,
                "parse_status": record.parse_status,
                "parse_error": record.parse_error,
            },
        )

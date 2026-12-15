from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable, Literal

from rdkit import Chem, DataStructs, rdBase
from rdkit.Chem import rdFingerprintGenerator

from .source import (
    FINGERPRINT_ALGORITHM,
    FINGERPRINT_BITS,
    ParsedSmiles,
)


StructureSearchMode = Literal["EXACT", "SUBSTRUCTURE", "SIMILARITY"]


class StructureSearchError(RuntimeError):
    pass


@dataclass(frozen=True)
class StructureSearchCandidate:
    cims_id: int
    canonical_smiles: str
    fingerprint_blob: bytes | None
    fingerprint_algorithm: str | None
    fingerprint_bits: int | None


@dataclass(frozen=True)
class StructureSearchMatch:
    cims_id: int
    score: float | None


def search_structures(
    *,
    parsed_query: ParsedSmiles,
    query_smarts: str | None = None,
    mode: StructureSearchMode,
    candidates: Iterable[StructureSearchCandidate],
    threshold: float,
    limit: int,
    offset: int,
) -> tuple[list[StructureSearchMatch], int]:
    if parsed_query.parse_status != "VALID" or not (
        parsed_query.canonical_smiles
    ):
        raise StructureSearchError(
            parsed_query.parse_error or "The structure query is invalid."
        )
    records = tuple(candidates)
    if mode == "EXACT":
        matches = sorted(
            (
                StructureSearchMatch(candidate.cims_id, None)
                for candidate in records
                if candidate.canonical_smiles
                == parsed_query.canonical_smiles
            ),
            key=lambda match: match.cims_id,
        )
    elif mode == "SUBSTRUCTURE":
        matches = _substructure_matches(
            parsed_query,
            records,
            query_smarts,
        )
    elif mode == "SIMILARITY":
        matches = _similarity_matches(parsed_query, records, threshold)
    else:
        raise StructureSearchError(f"Unsupported search mode: {mode!r}.")
    return matches[offset : offset + limit], len(matches)


def _substructure_matches(
    parsed_query: ParsedSmiles,
    candidates: tuple[StructureSearchCandidate, ...],
    query_smarts: str | None,
) -> list[StructureSearchMatch]:
    query_source = (
        query_smarts
        or canonicalize_substructure_query(
            parsed_query.canonical_smiles or ""
        )
    )
    query_molecule = _query_molecule(query_source)
    query_screen = Chem.PatternFingerprint(
        query_molecule,
        fpSize=FINGERPRINT_BITS,
    )
    query_morgan = _morgan_fingerprint(query_molecule)
    matches: list[StructureSearchMatch] = []
    for candidate in candidates:
        molecule, target_screen, target_morgan = _target_search_data(
            candidate.canonical_smiles
        )
        if not DataStructs.AllProbeBitsMatch(query_screen, target_screen):
            continue
        if not molecule.HasSubstructMatch(
            query_molecule,
            useChirality=True,
        ):
            continue
        matches.append(
            StructureSearchMatch(
                candidate.cims_id,
                round(
                    DataStructs.TanimotoSimilarity(
                        query_morgan,
                        target_morgan,
                    ),
                    6,
                ),
            )
        )
    matches.sort(key=lambda match: (-float(match.score or 0), match.cims_id))
    return matches


def canonicalize_substructure_query(source: str) -> str:
    molecule = _query_molecule(source)
    return Chem.MolToSmarts(molecule)


def molfile_to_substructure_query(source_molfile: str) -> str:
    with rdBase.BlockLogs():
        molecule = Chem.MolFromMolBlock(
            source_molfile,
            sanitize=True,
            removeHs=False,
        )
    if molecule is None or molecule.GetNumAtoms() == 0:
        raise StructureSearchError(
            "RDKit could not parse the supplied Molfile query."
        )
    return Chem.MolToSmarts(molecule)


def _similarity_matches(
    parsed_query: ParsedSmiles,
    candidates: tuple[StructureSearchCandidate, ...],
    threshold: float,
) -> list[StructureSearchMatch]:
    if parsed_query.fingerprint_blob is None:
        raise StructureSearchError(
            "The query did not produce a fingerprint."
        )
    query_fingerprint = _stored_fingerprint(
        parsed_query.fingerprint_blob,
        FINGERPRINT_ALGORITHM,
        FINGERPRINT_BITS,
        "query",
    )
    matches = []
    for candidate in candidates:
        target_fingerprint = (
            _stored_fingerprint(
                candidate.fingerprint_blob,
                candidate.fingerprint_algorithm,
                candidate.fingerprint_bits,
                f"CIMS {candidate.cims_id}",
            )
            if candidate.fingerprint_blob is not None
            else _target_search_data(candidate.canonical_smiles)[2]
        )
        score = DataStructs.TanimotoSimilarity(
            query_fingerprint,
            target_fingerprint,
        )
        if score >= threshold:
            matches.append(
                StructureSearchMatch(
                    candidate.cims_id,
                    round(score, 6),
                )
            )
    matches.sort(key=lambda match: (-float(match.score or 0), match.cims_id))
    return matches


def _stored_fingerprint(
    blob: bytes,
    algorithm: str | None,
    bits: int | None,
    description: str,
) -> DataStructs.ExplicitBitVect:
    if algorithm not in {None, FINGERPRINT_ALGORITHM}:
        raise StructureSearchError(
            f"{description} uses unsupported fingerprint algorithm "
            f"{algorithm!r}."
        )
    if bits not in {None, FINGERPRINT_BITS}:
        raise StructureSearchError(
            f"{description} uses unsupported fingerprint size {bits!r}."
        )
    try:
        return DataStructs.ExplicitBitVect(blob)
    except ValueError as exc:
        raise StructureSearchError(
            f"{description} has an invalid stored fingerprint."
        ) from exc


@lru_cache(maxsize=100_000)
def _target_search_data(
    canonical_smiles: str,
) -> tuple[
    Chem.Mol,
    DataStructs.ExplicitBitVect,
    DataStructs.ExplicitBitVect,
]:
    molecule = _molecule(canonical_smiles)
    return (
        molecule,
        Chem.PatternFingerprint(molecule, fpSize=FINGERPRINT_BITS),
        _morgan_fingerprint(molecule),
    )


def _morgan_fingerprint(
    molecule: Chem.Mol,
) -> DataStructs.ExplicitBitVect:
    return rdFingerprintGenerator.GetMorganGenerator(
        radius=2,
        fpSize=FINGERPRINT_BITS,
    ).GetFingerprint(molecule)


def _molecule(smiles: str) -> Chem.Mol:
    with rdBase.BlockLogs():
        molecule = Chem.MolFromSmiles(smiles)
    if molecule is None:
        raise StructureSearchError(
            f"Canonical structure {smiles!r} could not be parsed."
        )
    return molecule


@lru_cache(maxsize=10_000)
def _query_molecule(smarts: str) -> Chem.Mol:
    with rdBase.BlockLogs():
        molecule = Chem.MolFromSmarts(smarts)
    if molecule is None or molecule.GetNumAtoms() == 0:
        raise StructureSearchError(
            f"Substructure query {smarts!r} could not be parsed as SMARTS."
        )
    return molecule

from __future__ import annotations

import pytest

from backend.chemistry.search import (
    StructureSearchCandidate,
    StructureSearchError,
    search_structures,
)
from backend.chemistry.source import parse_structure_smiles


def _candidate(cims_id: int, smiles: str) -> StructureSearchCandidate:
    parsed = parse_structure_smiles(smiles)
    if parsed.canonical_smiles is None:
        raise AssertionError("Test structure did not parse.")
    return StructureSearchCandidate(
        cims_id=cims_id,
        canonical_smiles=parsed.canonical_smiles,
        fingerprint_blob=parsed.fingerprint_blob,
        fingerprint_algorithm="Morgan radius=2",
        fingerprint_bits=2048,
    )


@pytest.fixture()
def candidates() -> tuple[StructureSearchCandidate, ...]:
    return (
        _candidate(1, "CCO"),
        _candidate(2, "CCCO"),
        _candidate(3, "CC(=O)O"),
        _candidate(4, "c1ccccc1CO"),
    )


def test_exact_search_uses_canonical_structure(
    candidates: tuple[StructureSearchCandidate, ...],
) -> None:
    matches, total = search_structures(
        parsed_query=parse_structure_smiles("OCC"),
        mode="EXACT",
        candidates=candidates,
        threshold=0.0,
        limit=50,
        offset=0,
    )

    assert total == 1
    assert [match.cims_id for match in matches] == [1]


def test_substructure_search_verifies_fingerprint_candidates(
    candidates: tuple[StructureSearchCandidate, ...],
) -> None:
    matches, total = search_structures(
        parsed_query=parse_structure_smiles("CO"),
        mode="SUBSTRUCTURE",
        candidates=candidates,
        threshold=0.0,
        limit=50,
        offset=0,
    )

    assert total == 4
    assert {match.cims_id for match in matches} == {1, 2, 3, 4}
    assert all(match.score is not None for match in matches)


def test_substructure_search_treats_smiles_star_as_any_atom() -> None:
    matches, total = search_structures(
        parsed_query=parse_structure_smiles("C1C*CCO1"),
        mode="SUBSTRUCTURE",
        candidates=(
            _candidate(1, "C1CCOCC1"),
            _candidate(2, "C1CNCCC1"),
        ),
        threshold=0.0,
        limit=50,
        offset=0,
    )

    assert total == 1
    assert [match.cims_id for match in matches] == [1]


def test_structure_search_applies_offset_after_ranking(
    candidates: tuple[StructureSearchCandidate, ...],
) -> None:
    matches, total = search_structures(
        parsed_query=parse_structure_smiles("CO"),
        mode="SUBSTRUCTURE",
        candidates=candidates,
        threshold=0.0,
        limit=2,
        offset=1,
    )

    assert total == 4
    assert len(matches) == 2


def test_similarity_search_honours_threshold_and_order(
    candidates: tuple[StructureSearchCandidate, ...],
) -> None:
    matches, total = search_structures(
        parsed_query=parse_structure_smiles("CCO"),
        mode="SIMILARITY",
        candidates=candidates,
        threshold=0.55,
        limit=50,
        offset=0,
    )

    assert total >= 1
    assert matches[0].cims_id == 1
    assert matches[0].score == 1.0
    assert all((match.score or 0) >= 0.55 for match in matches)


def test_structure_search_rejects_invalid_query(
    candidates: tuple[StructureSearchCandidate, ...],
) -> None:
    with pytest.raises(StructureSearchError, match="could not parse"):
        search_structures(
            parsed_query=parse_structure_smiles("[not-smiles"),
            mode="EXACT",
            candidates=candidates,
            threshold=0.7,
            limit=10,
            offset=0,
        )

from __future__ import annotations

import pytest

from backend.inventory import BottleMoveError, resolve_move_location_type


def test_assigns_single_type_when_unclassified_bottle_moves() -> None:
    location_type, assigned = resolve_move_location_type(
        current_location_type=None,
        destination_kind="STORAGE",
        accepted_location_types={"FRIDGE"},
    )

    assert location_type == "FRIDGE"
    assert assigned is True


def test_unclassified_bottle_can_move_to_user_without_type() -> None:
    location_type, assigned = resolve_move_location_type(
        current_location_type=None,
        destination_kind="USER",
        accepted_location_types=set(),
    )

    assert location_type is None
    assert assigned is False


def test_checkout_does_not_classify_unclassified_bottle() -> None:
    with pytest.raises(BottleMoveError, match="Checkout to a user"):
        resolve_move_location_type(
            current_location_type=None,
            destination_kind="USER",
            accepted_location_types=set(),
            requested_location_type="FRIDGE",
        )


def test_requires_explicit_type_for_multi_type_destination() -> None:
    with pytest.raises(BottleMoveError, match="explicit location_type"):
        resolve_move_location_type(
            current_location_type=None,
            destination_kind="STORAGE",
            accepted_location_types={"FRIDGE", "ORGANIC_COMPOUNDS"},
        )


def test_accepts_explicit_type_for_multi_type_destination() -> None:
    location_type, assigned = resolve_move_location_type(
        current_location_type=None,
        destination_kind="STORAGE",
        accepted_location_types={"FRIDGE", "ORGANIC_COMPOUNDS"},
        requested_location_type="FRIDGE",
    )

    assert location_type == "FRIDGE"
    assert assigned is True


def test_classified_bottle_requires_destination_compatibility() -> None:
    with pytest.raises(BottleMoveError, match="not accepted"):
        resolve_move_location_type(
            current_location_type="FRIDGE",
            destination_kind="ROOM",
            accepted_location_types={"ORGANIC_COMPOUNDS"},
        )

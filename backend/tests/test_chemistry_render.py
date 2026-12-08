from __future__ import annotations

import pytest

from backend.chemistry.render import render_structure_svg


def test_renders_structure_as_svg() -> None:
    image = render_structure_svg("CCO", width=320, height=220)

    assert "<svg" in image
    assert "width='320px'" in image
    assert "height='220px'" in image


def test_rejects_invalid_canonical_smiles() -> None:
    with pytest.raises(ValueError, match="cannot be rendered"):
        render_structure_svg("[not-smiles")

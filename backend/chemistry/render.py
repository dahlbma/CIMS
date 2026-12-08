from __future__ import annotations

from rdkit import Chem, rdBase
from rdkit.Chem import rdDepictor
from rdkit.Chem.Draw import rdMolDraw2D


def render_structure_svg(
    canonical_smiles: str,
    *,
    width: int = 320,
    height: int = 220,
) -> str:
    if not 80 <= width <= 1_200:
        raise ValueError("Structure image width must be between 80 and 1200.")
    if not 60 <= height <= 800:
        raise ValueError("Structure image height must be between 60 and 800.")

    with rdBase.BlockLogs():
        molecule = Chem.MolFromSmiles(canonical_smiles)
        if molecule is None:
            raise ValueError("Canonical SMILES cannot be rendered.")
        rdDepictor.Compute2DCoords(molecule)
        drawer = rdMolDraw2D.MolDraw2DSVG(width, height)
        options = drawer.drawOptions()
        options.padding = 0.08
        options.bondLineWidth = 2.0
        options.clearBackground = True
        rdMolDraw2D.PrepareAndDrawMolecule(drawer, molecule)
        drawer.FinishDrawing()
        return drawer.GetDrawingText()

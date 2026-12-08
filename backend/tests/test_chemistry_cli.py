from __future__ import annotations

import json

from backend.chemistry.cli import main


def test_chemistry_validate_is_database_safe(
    tmp_path,
    capsys,
) -> None:
    report_path = tmp_path / "chemistry-report.json"

    result = main(
        [
            "validate",
            "--json",
            "--report",
            str(report_path),
        ]
    )

    assert result == 0
    output = json.loads(capsys.readouterr().out)
    persisted = json.loads(report_path.read_text(encoding="utf-8"))
    assert output == persisted
    assert output["committed"] is False
    assert output["valid_structures"] == 12_822

from __future__ import annotations

import json
from pathlib import Path

from backend.importer.cli import main


def test_import_without_commit_is_database_safe(
    tmp_path: Path,
    capsys,
) -> None:
    report_path = tmp_path / "report.json"
    result = main(
        [
            "import",
            "--json",
            "--report",
            str(report_path),
        ]
    )

    assert result == 0
    output = json.loads(capsys.readouterr().out)
    persisted = json.loads(report_path.read_text(encoding="utf-8"))
    assert output["mode"] == "dry_run"
    assert output["committed"] is False
    assert persisted == output


def test_commit_requires_database_configuration(
    tmp_path: Path,
    capsys,
    monkeypatch,
) -> None:
    monkeypatch.delenv("CIMS_DATABASE_URL", raising=False)
    monkeypatch.delenv("CIMS_DB_PASSWORD", raising=False)

    result = main(
        [
            "import",
            "--commit",
            "--json",
            "--report",
            str(tmp_path / "report.json"),
        ]
    )

    assert result == 1
    output = json.loads(capsys.readouterr().out)
    assert output["committed"] is False
    assert "CIMS_DB_PASSWORD" in output["error"]

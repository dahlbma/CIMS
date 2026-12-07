from __future__ import annotations

import pytest

from backend.settings import DatabaseConfigurationError, database_url


def test_uses_local_development_database_defaults(monkeypatch) -> None:
    credential = "fixture-value"
    monkeypatch.setenv("CIMS_DB_PASSWORD", credential)
    monkeypatch.delenv("CIMS_DATABASE_URL", raising=False)

    url = database_url()

    assert url.drivername == "mysql+pymysql"
    assert url.host == "localhost"
    assert url.port == 3306
    assert url.database == "CIMS"
    assert url.username == "cims_user"
    assert url.password == credential


def test_requires_password_for_default_connection(monkeypatch) -> None:
    monkeypatch.delenv("CIMS_DATABASE_URL", raising=False)
    monkeypatch.delenv("CIMS_DB_PASSWORD", raising=False)

    with pytest.raises(DatabaseConfigurationError):
        database_url()


def test_explicit_database_url_takes_precedence(monkeypatch) -> None:
    monkeypatch.delenv("CIMS_DB_PASSWORD", raising=False)

    url = database_url(
        "mysql+pymysql://db.example:3307/other"
    )

    assert url.host == "db.example"
    assert url.port == 3307
    assert url.database == "other"

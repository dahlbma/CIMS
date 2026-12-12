from __future__ import annotations

import subprocess

import pytest

from backend.settings import DatabaseConfigurationError, database_url


def test_uses_local_development_database_defaults(monkeypatch) -> None:
    credential = "fixture-value"
    monkeypatch.setenv("CIMS_DB_PASSWORD", credential)
    monkeypatch.delenv("CIMS_DATABASE_URL", raising=False)
    monkeypatch.delenv("CIMS_MYSQL_LOGIN_PATH", raising=False)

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
    monkeypatch.delenv("CIMS_MYSQL_LOGIN_PATH", raising=False)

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


def test_reads_mysql_login_path_without_exposing_password(monkeypatch) -> None:
    monkeypatch.delenv("CIMS_DATABASE_URL", raising=False)
    monkeypatch.delenv("CIMS_DB_PASSWORD", raising=False)

    def fake_run(command, **kwargs):
        assert command == [
            "my_print_defaults",
            "--login-path=cims",
            "--show",
            "client",
        ]
        assert kwargs == {
            "check": True,
            "capture_output": True,
            "text": True,
        }
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=(
                "--user=cims_user\n"
                "--password=fixture-secret\n"
                "--host=localhost\n"
                "--port=3306\n"
            ),
            stderr="",
        )

    monkeypatch.setattr("backend.settings.subprocess.run", fake_run)

    url = database_url(mysql_login_path="cims")

    assert url.username == "cims_user"
    assert url.password == "fixture-secret"
    assert url.host == "localhost"
    assert url.port == 3306
    assert url.database == "CIMS"


def test_login_path_with_explicit_host_ignores_merged_socket(
    monkeypatch,
) -> None:
    monkeypatch.delenv("CIMS_DATABASE_URL", raising=False)
    monkeypatch.delenv("CIMS_DB_PASSWORD", raising=False)

    def fake_run(command, **kwargs):
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=(
                "--socket=/var/lib/mysql/mysql.sock\n"
                "--user=cims_user\n"
                "--password=fixture-secret\n"
                "--host=127.0.0.1\n"
                "--port=3306\n"
            ),
            stderr="",
        )

    monkeypatch.setattr("backend.settings.subprocess.run", fake_run)

    url = database_url(mysql_login_path="cims")

    assert url.host == "127.0.0.1"
    assert url.port == 3306
    assert "unix_socket" not in dict(url.query)


def test_login_path_without_host_uses_socket(monkeypatch) -> None:
    monkeypatch.delenv("CIMS_DATABASE_URL", raising=False)
    monkeypatch.delenv("CIMS_DB_PASSWORD", raising=False)

    def fake_run(command, **kwargs):
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=(
                "--socket=/var/lib/mysql/mysql.sock\n"
                "--user=cims_user\n"
                "--password=fixture-secret\n"
            ),
            stderr="",
        )

    monkeypatch.setattr("backend.settings.subprocess.run", fake_run)

    url = database_url(mysql_login_path="cims")

    assert url.host == "localhost"
    assert dict(url.query) == {"unix_socket": "/var/lib/mysql/mysql.sock"}

from __future__ import annotations

import pytest

from backend.config import ApiSettings, Role, SettingsError


def test_reads_json_api_credentials(monkeypatch) -> None:
    monkeypatch.setenv("CIMS_LOGIN_USER", "")
    monkeypatch.setenv("CIMS_LOGIN_PASSWORD", "")
    monkeypatch.setenv(
        "CIMS_API_KEYS",
        (
            '{"reader-secret":{"user_code":"r-reader",'
            '"role":"READER"},"admin-secret":'
            '{"user_code":"r-admin","role":"ADMIN"}}'
        ),
    )

    settings = ApiSettings.from_environment()

    assert [
        (credential.user_code, credential.role)
        for credential in settings.api_credentials
    ] == [
        ("r-reader", Role.READER),
        ("r-admin", Role.ADMIN),
    ]


def test_invalid_api_role_is_configuration_error(monkeypatch) -> None:
    monkeypatch.delenv("CIMS_API_KEYS", raising=False)
    monkeypatch.setenv("CIMS_API_KEY", "secret")
    monkeypatch.setenv("CIMS_API_ROLE", "OWNER")

    with pytest.raises(SettingsError, match="READER, ADMIN or SUPERUSER"):
        ApiSettings.from_environment()


def test_reads_local_username_password_login(monkeypatch) -> None:
    monkeypatch.delenv("CIMS_API_KEYS", raising=False)
    monkeypatch.delenv("CIMS_API_KEY", raising=False)
    monkeypatch.setenv("CIMS_LOGIN_USER", "fixture-user")
    monkeypatch.setenv("CIMS_LOGIN_PASSWORD", "fixture-password")
    monkeypatch.setenv("CIMS_LOGIN_USER_CODE", "r-admin")
    monkeypatch.setenv("CIMS_LOGIN_ROLE", "ADMIN")

    settings = ApiSettings.from_environment()

    assert len(settings.login_credentials) == 1
    login = settings.login_credentials[0]
    assert login.username == "fixture-user"
    assert login.password == "fixture-password"
    assert login.api_credential.user_code == "r-admin"
    assert login.api_credential.role == Role.ADMIN
    assert login.api_credential.token
    assert login.api_credential in settings.api_credentials


def test_reads_label_printer_configuration(monkeypatch) -> None:
    monkeypatch.setenv("CIMS_LABEL_PRINTER", "Lab-ZD421")
    monkeypatch.setenv("CIMS_CUPS_SERVER", "")

    settings = ApiSettings.from_environment()

    assert settings.label_printer == "Lab-ZD421"
    assert settings.cups_server is None


def test_reads_superuser_login_configuration(monkeypatch) -> None:
    monkeypatch.delenv("CIMS_LOGIN_USER", raising=False)
    monkeypatch.delenv("CIMS_LOGIN_PASSWORD", raising=False)
    monkeypatch.setenv("CIMS_SUPERUSER_USER", "super")
    monkeypatch.setenv("CIMS_SUPERUSER_PASSWORD", "duper")
    monkeypatch.setenv("CIMS_SUPERUSER_USER_CODE", "super")

    settings = ApiSettings.from_environment()

    login = next(
        credential
        for credential in settings.login_credentials
        if credential.username == "super"
    )
    assert login.api_credential.role == Role.SUPERUSER
    assert login.api_credential.user_code == "super"

from __future__ import annotations

import pytest

from backend.config import ApiSettings, Role, SettingsError


def test_reads_json_api_credentials(monkeypatch) -> None:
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

    with pytest.raises(SettingsError, match="READER or ADMIN"):
        ApiSettings.from_environment()

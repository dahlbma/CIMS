from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass
from enum import StrEnum



class SettingsError(RuntimeError):
    pass


class Role(StrEnum):
    READER = "READER"
    ADMIN = "ADMIN"
    SUPERUSER = "SUPERUSER"


@dataclass(frozen=True)
class ApiCredential:
    token: str
    user_code: str
    role: Role


@dataclass(frozen=True)
class LoginCredential:
    username: str
    password: str
    api_credential: ApiCredential


@dataclass(frozen=True)
class ApiSettings:
    environment: str = "development"
    log_level: str = "INFO"
    label_printer: str = "HD-ZD421t"
    cups_server: str | None = "ipp.sys.kth.se:631"
    api_credentials: tuple[ApiCredential, ...] = ()
    login_credentials: tuple[LoginCredential, ...] = ()
    cors_origins: tuple[str, ...] = (
        "http://127.0.0.1:5175",
        "http://localhost:5175",
    )

    @classmethod
    def from_environment(cls) -> ApiSettings:
        raw_keys = os.environ.get("CIMS_API_KEYS")
        credentials: list[ApiCredential] = []
        if raw_keys:
            try:
                value = json.loads(raw_keys)
            except json.JSONDecodeError as exc:
                raise SettingsError(
                    "CIMS_API_KEYS must be valid JSON."
                ) from exc
            if isinstance(value, dict):
                value = [
                    {"token": token, **definition}
                    if isinstance(definition, dict)
                    else None
                    for token, definition in value.items()
                ]
            if not isinstance(value, list) or any(
                not isinstance(item, dict) for item in value
            ):
                raise SettingsError(
                    "CIMS_API_KEYS must be a JSON object or array of "
                    "credential objects."
                )
            for item in value:
                credentials.append(_credential_from_mapping(item))
        elif os.environ.get("CIMS_API_KEY"):
            try:
                role = Role(
                    os.environ.get("CIMS_API_ROLE", Role.READER.value)
                )
            except ValueError as exc:
                raise SettingsError(
                    "CIMS_API_ROLE must be READER, ADMIN or SUPERUSER."
                ) from exc
            credentials.append(
                ApiCredential(
                    token=os.environ["CIMS_API_KEY"],
                    user_code=os.environ.get(
                        "CIMS_API_USER_CODE", "cims-api"
                    ),
                    role=role,
                )
            )

        login_credentials: list[LoginCredential] = []
        login_username = os.environ.get("CIMS_LOGIN_USER")
        login_password = os.environ.get("CIMS_LOGIN_PASSWORD")
        if bool(login_username) != bool(login_password):
            raise SettingsError(
                "CIMS_LOGIN_USER and CIMS_LOGIN_PASSWORD must be set together."
            )
        if login_username and login_password:
            try:
                login_role = Role(
                    os.environ.get("CIMS_LOGIN_ROLE", Role.READER.value)
                )
            except ValueError as exc:
                raise SettingsError(
                    "CIMS_LOGIN_ROLE must be READER, ADMIN or SUPERUSER."
                ) from exc
            login_api_credential = ApiCredential(
                token=secrets.token_urlsafe(32),
                user_code=os.environ.get(
                    "CIMS_LOGIN_USER_CODE", login_username
                ),
                role=login_role,
            )
            credentials.append(login_api_credential)
            login_credentials.append(
                LoginCredential(
                    username=login_username,
                    password=login_password,
                    api_credential=login_api_credential,
                )
            )

        super_username = os.environ.get("CIMS_SUPERUSER_USER")
        super_password = os.environ.get("CIMS_SUPERUSER_PASSWORD")
        if bool(super_username) != bool(super_password):
            raise SettingsError(
                "CIMS_SUPERUSER_USER and CIMS_SUPERUSER_PASSWORD must be "
                "set together."
            )
        if super_username and super_password:
            super_user_code = os.environ.get(
                "CIMS_SUPERUSER_USER_CODE",
                super_username,
            ).strip()
            if not super_user_code:
                raise SettingsError(
                    "CIMS_SUPERUSER_USER_CODE must not be blank."
                )
            if any(
                credential.username == super_username
                for credential in login_credentials
            ):
                raise SettingsError(
                    "The CIMS superuser login username must be unique."
                )
            super_api_credential = ApiCredential(
                token=secrets.token_urlsafe(32),
                user_code=super_user_code,
                role=Role.SUPERUSER,
            )
            credentials.append(super_api_credential)
            login_credentials.append(
                LoginCredential(
                    username=super_username,
                    password=super_password,
                    api_credential=super_api_credential,
                )
            )

        label_printer = os.environ.get(
            "CIMS_LABEL_PRINTER",
            "HD-ZD421t",
        ).strip()
        if not label_printer:
            raise SettingsError("CIMS_LABEL_PRINTER must not be blank.")
        cups_server = os.environ.get(
            "CIMS_CUPS_SERVER",
            "ipp.sys.kth.se:631",
        ).strip() or None

        return cls(
            environment=os.environ.get("CIMS_ENVIRONMENT", "development"),
            log_level=os.environ.get("CIMS_LOG_LEVEL", "INFO").upper(),
            label_printer=label_printer,
            cups_server=cups_server,
            api_credentials=tuple(credentials),
            login_credentials=tuple(login_credentials),
            cors_origins=tuple(
                origin.strip()
                for origin in os.environ.get(
                    "CIMS_CORS_ORIGINS",
                    (
                        "http://127.0.0.1:5175,"
                        "http://localhost:5175"
                    ),
                ).split(",")
                if origin.strip()
            ),
        )


def _credential_from_mapping(value: dict[str, object]) -> ApiCredential:
    try:
        token = str(value["token"])
        user_code = str(value["user_code"])
        role = Role(str(value["role"]))
    except (KeyError, ValueError) as exc:
        raise SettingsError(
            "Each CIMS_API_KEYS credential requires token, user_code and "
            "role (READER, ADMIN or SUPERUSER)."
        ) from exc
    if not token or not user_code:
        raise SettingsError(
            "CIMS_API_KEYS token and user_code must not be blank."
        )
    return ApiCredential(token=token, user_code=user_code, role=role)

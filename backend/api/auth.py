from __future__ import annotations

import secrets
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.config import ApiCredential, ApiSettings, LoginCredential, Role


bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    user_code: str
    role: Role


def get_api_settings(request: Request) -> ApiSettings:
    return request.app.state.settings


def get_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
    settings: ApiSettings = Depends(get_api_settings),
) -> Principal:
    if not settings.api_credentials:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="API authentication is not configured.",
        )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A bearer token is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    credential = _find_credential(
        credentials.credentials,
        settings.api_credentials,
    )
    if credential is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return Principal(
        user_code=credential.user_code,
        role=credential.role,
    )


def require_reader(
    principal: Principal = Depends(get_principal),
) -> Principal:
    return principal


def require_admin(
    principal: Principal = Depends(get_principal),
) -> Principal:
    if principal.role not in {Role.ADMIN, Role.SUPERUSER}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator role required.",
        )
    return principal


def require_superuser(
    principal: Principal = Depends(get_principal),
) -> Principal:
    if principal.role != Role.SUPERUSER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Superuser role required.",
        )
    return principal


def authenticate_login(
    username: str,
    password: str,
    credentials: tuple[LoginCredential, ...],
) -> LoginCredential | None:
    matched = None
    for credential in credentials:
        if secrets.compare_digest(username, credential.username) and (
            secrets.compare_digest(password, credential.password)
        ):
            matched = credential
    return matched


def _find_credential(
    token: str,
    credentials: tuple[ApiCredential, ...],
) -> ApiCredential | None:
    matched = None
    for credential in credentials:
        if secrets.compare_digest(token, credential.token):
            matched = credential
    return matched

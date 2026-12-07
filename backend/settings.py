from __future__ import annotations

import os

from sqlalchemy.engine import URL, make_url


class DatabaseConfigurationError(RuntimeError):
    pass


def database_url(explicit_url: str | None = None) -> URL:
    configured_url = explicit_url or os.environ.get("CIMS_DATABASE_URL")
    if configured_url:
        return make_url(configured_url)

    password = os.environ.get("CIMS_DB_PASSWORD")
    if not password:
        raise DatabaseConfigurationError(
            "Set CIMS_DB_PASSWORD or provide --database-url before committing "
            "an import."
        )

    return URL.create(
        "mysql+pymysql",
        username=os.environ.get("CIMS_DB_USER", "cims_user"),
        password=password,
        host=os.environ.get("CIMS_DB_HOST", "localhost"),
        port=int(os.environ.get("CIMS_DB_PORT", "3306")),
        database=os.environ.get("CIMS_DB_NAME", "CIMS"),
    )

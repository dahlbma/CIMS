from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import create_engine, text


MIGRATION_PATH = (
    Path(__file__).parents[2]
    / "alembic/versions/20261215_0006_add_superuser.py"
)


def test_superuser_migration_creates_active_account(monkeypatch) -> None:
    spec = importlib.util.spec_from_file_location(
        "add_superuser",
        MIGRATION_PATH,
    )
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)

    engine = create_engine("sqlite+pysqlite://")
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE users (
                    user_code VARCHAR(32) PRIMARY KEY,
                    display_name VARCHAR(160) NOT NULL,
                    is_active INTEGER NOT NULL
                )
                """
            )
        )
        monkeypatch.setattr(
            migration,
            "op",
            SimpleNamespace(get_bind=lambda: connection),
        )

        migration.upgrade()
        migration.upgrade()

        assert connection.execute(
            text(
                """
                SELECT user_code, display_name, is_active
                  FROM users
                 WHERE user_code = 'super'
                """
            )
        ).one() == ("super", "CIMS Superuser", 1)

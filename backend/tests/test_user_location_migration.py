from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import create_engine, text


MIGRATION_PATH = (
    Path(__file__).parents[2]
    / "alembic/versions/20261215_0007_add_user_locations.py"
)


def test_user_location_migration_is_idempotent(monkeypatch) -> None:
    spec = importlib.util.spec_from_file_location(
        "add_user_locations",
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
                CREATE TABLE locations (
                    id INTEGER PRIMARY KEY,
                    kind TEXT NOT NULL,
                    is_active INTEGER NOT NULL
                )
                """
            )
        )
        connection.execute(
            text(
                """
                CREATE TABLE users (
                    user_code TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    is_active INTEGER NOT NULL
                )
                """
            )
        )
        connection.execute(
            text(
                """
                CREATE TABLE sub_locations (
                    id INTEGER PRIMARY KEY,
                    location_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    barcode TEXT,
                    user_code TEXT,
                    is_active INTEGER NOT NULL
                )
                """
            )
        )
        connection.execute(
            text(
                """
                INSERT INTO locations (id, kind, is_active)
                VALUES (21, 'USER_HUB', 1)
                """
            )
        )
        connection.execute(
            text(
                """
                INSERT INTO users (user_code, display_name, is_active)
                VALUES
                    ('existing', 'Existing User', 1),
                    ('missing', 'Missing User', 1),
                    ('inactive', 'Inactive User', 0)
                """
            )
        )
        connection.execute(
            text(
                """
                INSERT INTO sub_locations (
                    id,
                    location_id,
                    name,
                    kind,
                    barcode,
                    user_code,
                    is_active
                ) VALUES (
                    1,
                    21,
                    'Old location',
                    'USER',
                    'existing',
                    'existing',
                    1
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

        locations = connection.execute(
            text(
                """
                SELECT user_code
                  FROM sub_locations
                 WHERE kind = 'USER'
                 ORDER BY user_code
                """
            )
        ).scalars().all()
        assert locations == ["existing", "missing"]

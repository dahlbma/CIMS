from __future__ import annotations

import os
import subprocess

from sqlalchemy.engine import URL, make_url


class DatabaseConfigurationError(RuntimeError):
    pass


def database_url(
    explicit_url: str | None = None,
    mysql_login_path: str | None = None,
) -> URL:
    configured_url = explicit_url or os.environ.get("CIMS_DATABASE_URL")
    if configured_url:
        return make_url(configured_url)

    login_path = mysql_login_path or os.environ.get("CIMS_MYSQL_LOGIN_PATH")
    if login_path:
        return _database_url_from_mysql_login_path(login_path)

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


def _database_url_from_mysql_login_path(login_path: str) -> URL:
    try:
        profile = subprocess.run(
            [
                "my_print_defaults",
                f"--login-path={login_path}",
                "--show",
                "client",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise DatabaseConfigurationError(
            "my_print_defaults is required when using a MySQL login path."
        ) from exc
    except subprocess.CalledProcessError as exc:
        raise DatabaseConfigurationError(
            f"Unable to read MySQL login path {login_path!r}."
        ) from exc

    options: dict[str, str] = {}
    for line in profile.stdout.splitlines():
        if line.startswith("--") and "=" in line:
            key, value = line[2:].split("=", 1)
            options[key] = value

    username = options.get("user")
    if not username:
        raise DatabaseConfigurationError(
            f"MySQL login path {login_path!r} does not define a user."
        )

    try:
        port = int(options["port"]) if options.get("port") else 3306
    except ValueError as exc:
        raise DatabaseConfigurationError(
            f"MySQL login path {login_path!r} contains an invalid port."
        ) from exc

    # An explicit host means TCP (matching MySQL client semantics). The
    # socket is only honored when the login path defines no host at all,
    # so a globally merged --socket default never overrides it.
    query = (
        {"unix_socket": options["socket"]}
        if options.get("socket") and not options.get("host")
        else {}
    )
    return URL.create(
        "mysql+pymysql",
        username=username,
        password=options.get("password"),
        host=options.get("host", "localhost"),
        port=port,
        database=os.environ.get("CIMS_DB_NAME", "CIMS"),
        query=query,
    )

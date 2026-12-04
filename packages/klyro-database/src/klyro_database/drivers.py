from __future__ import annotations

import importlib.util
from collections.abc import Mapping
from enum import StrEnum
from typing import Any

from sqlalchemy.engine import make_url

from klyro_database.exceptions import DriverError

__all__ = [
    "DatabaseDriver",
    "build_connect_args",
    "driver_for_url",
    "is_memory_sqlite",
    "normalize_database_url",
    "redacted_url",
    "validate_driver_available",
]


class DatabaseDriver(StrEnum):
    """Database drivers implemented by Klyro."""

    SQLITE = "sqlite"
    POSTGRESQL = "postgresql"
    MYSQL = "mysql"


_DRIVER_MODULES: dict[DatabaseDriver, str] = {
    DatabaseDriver.SQLITE: "aiosqlite",
    DatabaseDriver.POSTGRESQL: "asyncpg",
    DatabaseDriver.MYSQL: "aiomysql",
}

_DRIVER_EXTRAS: dict[DatabaseDriver, str] = {
    DatabaseDriver.SQLITE: "klyro-database",
    DatabaseDriver.POSTGRESQL: "klyro-database[postgres]",
    DatabaseDriver.MYSQL: "klyro-database[mysql]",
}

_SCHEME_ALIASES: dict[str, str] = {
    "sqlite": "sqlite+aiosqlite",
    "sqlite+aiosqlite": "sqlite+aiosqlite",
    "postgres": "postgresql+asyncpg",
    "postgresql": "postgresql+asyncpg",
    "postgresql+asyncpg": "postgresql+asyncpg",
    "mysql": "mysql+aiomysql",
    "mysql+aiomysql": "mysql+aiomysql",
}


def normalize_database_url(url: str) -> str:
    """Normalize a supported URL to its async SQLAlchemy driver form.

    Common URLs such as ``postgresql://`` and ``mysql://`` are mapped to the
    async driver. Unsupported or synchronous-only driver names are rejected
    explicitly rather than silently changed.
    """
    if not isinstance(url, str) or not url.strip():
        raise DriverError("Database URL must be a non-empty string")
    candidate = url.strip()
    scheme, separator, remainder = candidate.partition("://")
    if not separator or not scheme or not remainder:
        raise DriverError(
            "Database URL must include a scheme and connection target "
            "(for example sqlite+aiosqlite:///database/database.sqlite)"
        )

    normalized_scheme = _SCHEME_ALIASES.get(scheme.lower())
    if normalized_scheme is None:
        raise DriverError(
            f"Unsupported database driver {scheme!r}; use sqlite+aiosqlite, "
            "postgresql+asyncpg, or mysql+aiomysql"
        )
    normalized = f"{normalized_scheme}://{remainder}"
    try:
        make_url(normalized)
    except Exception as exc:
        raise DriverError(f"Invalid database URL for driver {normalized_scheme!r}") from exc
    return normalized


def driver_for_url(url: str) -> DatabaseDriver:
    """Return the Klyro driver for a normalized or supported URL."""
    normalized = normalize_database_url(url)
    scheme = normalized.partition("://")[0]
    if scheme.startswith("sqlite+"):
        return DatabaseDriver.SQLITE
    if scheme.startswith("postgresql+"):
        return DatabaseDriver.POSTGRESQL
    if scheme.startswith("mysql+"):
        return DatabaseDriver.MYSQL
    raise DriverError(f"Unsupported database driver: {scheme!r}")


def validate_driver_available(url: str) -> DatabaseDriver:
    """Ensure the async driver module for ``url`` is installed."""
    driver = driver_for_url(url)
    module = _DRIVER_MODULES[driver]
    if importlib.util.find_spec(module) is None:
        extra = _DRIVER_EXTRAS[driver]
        raise DriverError(f"Database driver module {module!r} is not installed; install {extra}")
    return driver


def redacted_url(url: str) -> str:
    """Render a URL with its password removed for diagnostics."""
    try:
        return make_url(normalize_database_url(url)).render_as_string(hide_password=True)
    except Exception:
        return "<invalid database URL>"


def is_memory_sqlite(url: str) -> bool:
    """Return whether a normalized SQLite URL targets an in-memory database."""
    parsed = make_url(url)
    return parsed.get_backend_name() == "sqlite" and parsed.database in (None, "", ":memory:")


def build_connect_args(
    url: str,
    *,
    query_timeout: float | None,
    connect_args: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build driver-specific connect arguments without mutating caller input."""
    driver = driver_for_url(url)
    resolved = dict(connect_args or {})
    if query_timeout is not None:
        if driver is DatabaseDriver.SQLITE:
            resolved.setdefault("timeout", query_timeout)
        elif driver is DatabaseDriver.POSTGRESQL:
            resolved.setdefault("command_timeout", query_timeout)
        elif driver is DatabaseDriver.MYSQL:
            # MySQL has no single portable statement timeout exposed consistently
            # by aiomysql. Use driver-specific connect_args when required.
            pass
    return resolved

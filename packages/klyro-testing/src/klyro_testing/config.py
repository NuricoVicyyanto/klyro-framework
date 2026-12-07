# ruff: noqa: PT028
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from klyro import Config

__all__ = ["TEST_DATABASE_URL", "test_config"]

TEST_DATABASE_URL = "sqlite+aiosqlite:///./storage/testing.sqlite3"


def test_config(
    overrides: Mapping[str, Any] | None = None,
    *,
    database_url: str = TEST_DATABASE_URL,
    debug: bool = True,
) -> Config:
    """Build an immutable testing config without production defaults."""
    values: dict[str, Any] = {
        "app": {"name": "klyro-test", "env": "testing", "debug": debug},
        "server": {"host": "127.0.0.1", "port": 8000},
        "database": {"url": database_url, "echo": False},
        "cache": {"driver": "memory", "prefix": "test"},
        "queue": {"driver": "memory", "queue": "default"},
        "security": {
            "session": {"driver": "memory", "cookie_secure": False},
            "csrf": {"enabled": False},
            "rate_limit": {"enabled": False},
        },
        "view": {"auto_reload": True, "cache_templates": False},
        "assets": {"cache_max_age": 0},
        "vite": {"mode": "production"},
    }
    if overrides:
        _merge(values, overrides)
    return Config(values)


def _merge(target: dict[str, Any], values: Mapping[str, Any]) -> None:
    for key, value in values.items():
        if isinstance(value, Mapping) and isinstance(target.get(key), dict):
            _merge(target[key], value)
        else:
            target[key] = value

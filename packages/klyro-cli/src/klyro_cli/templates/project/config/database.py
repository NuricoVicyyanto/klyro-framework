from __future__ import annotations

import os

CONFIG: dict[str, object] = {
    "default": "default",
    "connections": {
        "default": {
            "url": os.getenv(
                "DATABASE_URL",
                "sqlite+aiosqlite:///database/database.sqlite",
            ),
            "echo": os.getenv("DB_ECHO", "false"),
            "pool_size": os.getenv("DB_POOL_SIZE", "5"),
            "max_overflow": os.getenv("DB_MAX_OVERFLOW", "10"),
            "pool_timeout": os.getenv("DB_POOL_TIMEOUT", "30"),
            "pool_recycle": os.getenv("DB_POOL_RECYCLE", "1800"),
            "query_timeout": os.getenv("DB_QUERY_TIMEOUT", "30"),
        }
    },
    "health_check_on_startup": os.getenv("DB_HEALTH_CHECK", "false"),
}

ENVIRONMENTS: dict[str, dict[str, object]] = {
    "testing": {
        "connections": {
            "default": {
                "url": "sqlite+aiosqlite:///database/testing.sqlite",
            }
        }
    },
}

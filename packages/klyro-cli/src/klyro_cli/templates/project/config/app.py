from __future__ import annotations

import os

CONFIG: dict[str, str] = {
    "name": os.getenv("APP_NAME", "__PROJECT_NAME__"),
    "env": os.getenv("APP_ENV", "development"),
    "debug": os.getenv("APP_DEBUG", "false"),
    "url": os.getenv("APP_URL", "http://127.0.0.1:8000"),
    "key": os.getenv("APP_KEY", ""),
}

ENVIRONMENTS: dict[str, dict[str, str]] = {
    "testing": {"debug": "true"},
    "production": {"debug": "false"},
}

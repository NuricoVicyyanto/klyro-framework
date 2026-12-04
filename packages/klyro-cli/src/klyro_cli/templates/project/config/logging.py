from __future__ import annotations

import os

CONFIG: dict[str, str] = {
    "level": os.getenv("LOG_LEVEL", "INFO"),
    "format": "%(asctime)s %(levelname)s %(name)s: %(message)s",
}

ENVIRONMENTS: dict[str, dict[str, str]] = {
    "testing": {"level": "WARNING"},
    "production": {"level": "INFO"},
}

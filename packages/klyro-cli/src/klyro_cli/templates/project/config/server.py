from __future__ import annotations

import os

CONFIG: dict[str, str] = {
    "host": os.getenv("APP_HOST", "127.0.0.1"),
    "port": os.getenv("APP_PORT", "8000"),
}

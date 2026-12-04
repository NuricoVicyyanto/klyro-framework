from __future__ import annotations

import os

CONFIG: dict[str, str] = {
    "driver": os.getenv("CACHE_DRIVER", "null"),
    "prefix": os.getenv("CACHE_PREFIX", "klyro"),
}

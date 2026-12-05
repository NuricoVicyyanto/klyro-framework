from __future__ import annotations

import os

CONFIG: dict[str, object] = {
    "default": "default",
    "prefix": "klyro",
    "stores": {
        "default": {
            "driver": os.getenv("CACHE_DRIVER", "memory"),
            "prefix": os.getenv("CACHE_PREFIX", "klyro"),
            "default_ttl": os.getenv("CACHE_TTL", "300"),
            "url": os.getenv("REDIS_URL") or None,
        }
    },
}

ENVIRONMENTS: dict[str, dict[str, object]] = {
    "testing": {
        "stores": {
            "default": {
                "driver": "memory",
                "default_ttl": "60",
            }
        }
    }
}

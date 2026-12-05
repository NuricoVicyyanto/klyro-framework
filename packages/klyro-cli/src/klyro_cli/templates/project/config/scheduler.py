from __future__ import annotations

import os

CONFIG: dict[str, object] = {
    "timezone": os.getenv("SCHEDULER_TIMEZONE", "UTC"),
    "lock_driver": os.getenv("SCHEDULER_LOCK", "memory"),
    "redis_url": os.getenv("REDIS_URL") or None,
    "lock_timeout": os.getenv("SCHEDULER_LOCK_TIMEOUT", "3600"),
}

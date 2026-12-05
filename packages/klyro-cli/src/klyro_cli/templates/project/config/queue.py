from __future__ import annotations

import os

CONFIG: dict[str, object] = {
    "driver": os.getenv("QUEUE_DRIVER", "memory"),
    "queue": os.getenv("QUEUE_NAME", "default"),
    "url": os.getenv("REDIS_URL") or None,
    "max_attempts": os.getenv("QUEUE_MAX_ATTEMPTS", "3"),
    "retry_delay": os.getenv("QUEUE_RETRY_DELAY", "5"),
    "job_timeout": os.getenv("QUEUE_JOB_TIMEOUT", "300"),
    "poll_interval": os.getenv("QUEUE_POLL_INTERVAL", "0.1"),
}

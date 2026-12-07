from __future__ import annotations

import os

CONFIG: dict[str, str] = {
    "host": os.getenv("APP_HOST", "127.0.0.1"),
    "port": os.getenv("APP_PORT", "8000"),
    "max_body_size": os.getenv("MAX_BODY_SIZE", str(16 * 1024 * 1024)),
    "request_timeout": os.getenv("REQUEST_TIMEOUT", "30"),
    "max_concurrent_requests": os.getenv("MAX_CONCURRENT_REQUESTS", ""),
}

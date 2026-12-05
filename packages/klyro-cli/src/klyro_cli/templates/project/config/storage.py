from __future__ import annotations

import os

CONFIG: dict[str, object] = {
    "default": "local",
    "disks": {
        "local": {
            "driver": "local",
            "root": os.getenv("STORAGE_ROOT", "storage/app"),
            "public_base_url": os.getenv("STORAGE_URL") or None,
            "upload_limit": os.getenv("STORAGE_UPLOAD_LIMIT", str(20 * 1024 * 1024)),
        },
    },
}

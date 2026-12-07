from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

CONFIG: dict[str, object] = {
    "base_path": str(BASE_DIR),
    "url_prefix": os.getenv("ASSET_URL_PREFIX", "/static"),
    "public_dir": "public",
    "assets_dir": "resources/assets",
    "build_dir": "public/static",
    "manifest": "public/static/manifest.json",
    "cache_max_age": os.getenv("ASSET_CACHE_MAX_AGE", "3600"),
    "vite_dev_server": os.getenv("VITE_DEV_SERVER") or None,
    "vite_manifest": os.getenv("VITE_MANIFEST") or None,
}

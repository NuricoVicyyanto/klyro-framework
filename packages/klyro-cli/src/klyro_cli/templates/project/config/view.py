from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

CONFIG: dict[str, object] = {
    "base_path": str(BASE_DIR),
    "template_dirs": ("resources/views",),
    "auto_reload": os.getenv("VIEW_AUTO_RELOAD", "true"),
    "cache_templates": os.getenv("VIEW_CACHE", "false"),
    "cache_dir": "storage/framework/views",
    "autoescape": "true",
    "default_layout": None,
}


ENVIRONMENTS: dict[str, dict[str, object]] = {
    "testing": {"auto_reload": "true", "cache_templates": "false"},
    "production": {"auto_reload": "false", "cache_templates": "true"},
}

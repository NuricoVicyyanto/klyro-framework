from __future__ import annotations

import os

CONFIG: dict[str, object] = {
    "mode": os.getenv("VITE_MODE", "production"),
    "dev_server": os.getenv("VITE_DEV_SERVER", "http://localhost:5173"),
    "manifest": os.getenv("VITE_MANIFEST", "public/build/.vite/manifest.json"),
    "build_dir": "public/build",
    "base_url": os.getenv("VITE_BASE_URL", "/build"),
    "react_refresh": os.getenv("VITE_REACT_REFRESH", "false"),
}

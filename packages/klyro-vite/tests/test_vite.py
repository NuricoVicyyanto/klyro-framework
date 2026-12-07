from __future__ import annotations

import json
from pathlib import Path

import pytest

from klyro_vite import (
    Vite,
    ViteConfig,
    ViteConfigurationError,
    ViteError,
    ViteManifest,
)


def _manifest(tmp_path: Path) -> None:
    path = tmp_path / "public" / "build" / ".vite" / "manifest.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(
            {
                "resources/js/app.js": {
                    "file": "assets/app-a1b2c3.js",
                    "css": ["assets/app-d4e5f6.css"],
                    "imports": ["_vendor.js"],
                },
                "_vendor.js": {"file": "assets/vendor-999.js"},
            }
        ),
        encoding="utf-8",
    )


async def test_vite_production_manifest_and_tags(tmp_path: Path) -> None:
    _manifest(tmp_path)
    vite = Vite(ViteConfig(base_path=str(tmp_path), mode="production"))
    entry = vite.entry("resources/js/app.js")

    assert vite.is_dev is False
    assert entry.js_url == "/build/assets/app-a1b2c3.js"
    assert entry.css_urls == ("/build/assets/app-d4e5f6.css",)
    assert vite.asset("resources/js/app.js") == "/build/assets/app-a1b2c3.js"
    scripts = str(vite.script_tags("resources/js/app.js"))
    styles = str(vite.style_tags("resources/js/app.js"))
    assert 'src="/build/assets/app-a1b2c3.js"' in scripts
    assert 'rel="modulepreload" href="/build/assets/vendor-999.js"' in scripts
    assert 'href="/build/assets/app-d4e5f6.css"' in styles


async def test_vite_development_client_hmr_and_react_refresh(tmp_path: Path) -> None:
    vite = Vite(
        ViteConfig(
            base_path=str(tmp_path),
            mode="development",
            react_refresh=True,
        )
    )
    entry = vite.entry("resources/js/app.js")
    scripts = str(vite.script_tags("resources/js/app.js"))

    assert entry.is_dev is True
    assert entry.js_url == "http://localhost:5173/resources/js/app.js"
    assert "http://localhost:5173/@vite/client" in scripts
    assert "http://localhost:5173/@react-refresh" in scripts
    assert "http://localhost:5173/resources/js/app.js" in scripts
    assert vite.client_url.endswith("/@vite/client")


async def test_vite_missing_manifest_or_entry_is_actionable(tmp_path: Path) -> None:
    vite = Vite(ViteConfig(base_path=str(tmp_path), mode="production"))
    with pytest.raises(ViteError, match="manifest not found"):
        vite.asset("resources/js/app.js")

    _manifest(tmp_path)
    with pytest.raises(ViteError, match="not present"):
        vite.asset("resources/js/missing.js")


async def test_vite_configuration_validation(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="dev_server"):
        ViteConfig(dev_server="localhost:5173")
    with pytest.raises(ValueError, match="base_url"):
        ViteConfig(base_url="build")
    with pytest.raises(ViteConfigurationError):
        ViteConfig.from_mapping({"dev_server": 123})

    manifest = ViteManifest(tmp_path / "missing.json")
    with pytest.raises(ViteError, match="manifest not found"):
        manifest.load()

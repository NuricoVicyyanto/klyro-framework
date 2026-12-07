from __future__ import annotations

import hashlib
import json
import mimetypes
import shutil
from pathlib import Path
from typing import Any

from klyro_view.config import AssetConfig
from klyro_view.exceptions import AssetError

__all__ = ["AssetManager", "ViteAssets"]


def _safe_relative(path: str) -> str:
    if not isinstance(path, str) or not path or "\x00" in path:
        raise AssetError("Asset paths must be non-empty strings")
    normalized = path.replace("\\", "/").lstrip("/")
    parts = normalized.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise AssetError("Asset paths cannot contain empty, '.', or '..' segments")
    return "/".join(parts)


class AssetManager:
    """Resolve and build local static assets with safe path handling."""

    def __init__(self, config: AssetConfig | None = None) -> None:
        self.config = config or AssetConfig()
        self.base_path = Path(self.config.base_path).expanduser().resolve()
        self.public_dir = (self.base_path / self.config.public_dir).resolve()
        self.assets_dir = (self.base_path / self.config.assets_dir).resolve()
        self.build_dir = (self.base_path / self.config.build_dir).resolve()
        self.manifest_path = (self.base_path / self.config.manifest).resolve()
        self._manifest: dict[str, Any] | None = None
        self.vite: ViteAssets | None = None
        if self.config.vite_manifest:
            self.vite = ViteAssets(
                manifest=(self.base_path / self.config.vite_manifest).resolve(),
                dev_server=self.config.vite_dev_server,
            )

    @property
    def roots(self) -> tuple[Path, ...]:
        return (self.public_dir, self.assets_dir, self.build_dir)

    def url(self, path: str) -> str:
        relative = _safe_relative(path)
        if self.vite is not None and self.vite.exists():
            vite_url = self.vite.url(relative)
            if vite_url is not None:
                return vite_url
        manifest = self.manifest()
        mapped = manifest.get(relative)
        if isinstance(mapped, str):
            relative = mapped
        elif isinstance(mapped, dict) and isinstance(mapped.get("file"), str):
            relative = str(mapped["file"])
        return f"{self.config.url_prefix}/{relative.lstrip('/')}"

    def manifest(self) -> dict[str, Any]:
        if self._manifest is not None:
            return self._manifest
        if not self.manifest_path.is_file():
            self._manifest = {}
            return self._manifest
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise AssetError(f"Could not read asset manifest: {exc}") from exc
        if not isinstance(data, dict):
            raise AssetError("Asset manifest must be a JSON object")
        self._manifest = data
        return data

    def resolve(self, path: str) -> Path | None:
        relative = _safe_relative(path)
        for root in self.roots:
            candidate = (root / relative).resolve()
            try:
                if candidate.is_file() and candidate.is_relative_to(root):
                    return candidate
            except OSError:
                continue
        return None

    def content_type(self, path: str | Path) -> str:
        value = str(path)
        return mimetypes.guess_type(value)[0] or "application/octet-stream"

    def build(self) -> dict[str, str]:
        """Copy assets with content hashes and write a manifest.

        This is asset fingerprinting, not a JavaScript bundler. Production
        applications may use the optional Vite manifest adapter instead.
        """
        if not self.assets_dir.is_dir():
            raise AssetError(f"Asset source directory does not exist: {self.assets_dir}")
        manifest: dict[str, str] = {}
        for source in sorted(self.assets_dir.rglob("*")):
            if not source.is_file():
                continue
            relative = source.relative_to(self.assets_dir).as_posix()
            digest = hashlib.sha256(source.read_bytes()).hexdigest()[:12]
            stem = source.stem
            suffix = source.suffix
            hashed = f"{stem}.{digest}{suffix}"
            target = self.build_dir / relative
            target = target.with_name(hashed)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            manifest[relative] = target.relative_to(self.build_dir).as_posix()
        self.build_dir.mkdir(parents=True, exist_ok=True)
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self.manifest_path.write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        self._manifest = manifest
        return manifest

    def clear(self) -> None:
        if self.build_dir.exists():
            shutil.rmtree(self.build_dir)
        self._manifest = None


class ViteAssets:
    """Optional adapter for a Vite-generated manifest."""

    def __init__(self, *, manifest: Path, dev_server: str | None = None) -> None:
        self.manifest_path = manifest
        self.dev_server = dev_server.rstrip("/") if dev_server else None
        self._manifest: dict[str, Any] | None = None

    def exists(self) -> bool:
        return bool(self.dev_server) or self.manifest_path.is_file()

    def manifest(self) -> dict[str, Any]:
        if self._manifest is not None:
            return self._manifest
        if not self.manifest_path.is_file():
            self._manifest = {}
            return self._manifest
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise AssetError(f"Could not read Vite manifest: {exc}") from exc
        if not isinstance(data, dict):
            raise AssetError("Vite manifest must be a JSON object")
        self._manifest = data
        return data

    def url(self, entry: str) -> str | None:
        if self.dev_server:
            return f"{self.dev_server}/{entry.lstrip('/')}"
        value = self.manifest().get(entry)
        if isinstance(value, str):
            return f"/build/{value.lstrip('/')}"
        if isinstance(value, dict) and isinstance(value.get("file"), str):
            return f"/build/{str(value['file']).lstrip('/')}"
        return None

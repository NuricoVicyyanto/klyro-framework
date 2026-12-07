from __future__ import annotations

import html
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from markupsafe import Markup
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from klyro_vite.exceptions import ViteConfigurationError, ViteError

__all__ = ["Vite", "ViteConfig", "ViteEntry", "ViteManifest"]


class ViteConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    base_path: str = "."
    mode: Literal["development", "production"] = "production"
    dev_server: str = "http://localhost:5173"
    manifest: str = "public/build/.vite/manifest.json"
    build_dir: str = "public/build"
    base_url: str = "/build"
    react_refresh: bool = False

    @field_validator("dev_server")
    @classmethod
    def valid_dev_server(cls, value: str) -> str:
        normalized = value.strip().rstrip("/")
        if not normalized.startswith(("http://", "https://")):
            raise ValueError("dev_server must start with http:// or https://")
        return normalized

    @field_validator("base_url")
    @classmethod
    def valid_base_url(cls, value: str) -> str:
        normalized = value.strip().rstrip("/")
        if not normalized.startswith("/"):
            raise ValueError("base_url must start with '/'")
        return normalized

    @property
    def is_dev(self) -> bool:
        return self.mode == "development"

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> ViteConfig:
        try:
            return cls.model_validate(dict(values))
        except ValidationError as exc:
            raise ViteConfigurationError(f"Invalid Vite configuration: {exc}") from exc


def _normalize_entry(entry: str) -> str:
    value = entry.replace("\\", "/").lstrip("/")
    if not value or ".." in value.split("/"):
        raise ViteError(f"Invalid Vite entry: {entry!r}")
    return value


class ViteManifest:
    """Parsed Vite manifest with exact entry and CSS lookup."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._data: dict[str, Any] | None = None

    def load(self) -> dict[str, Any]:
        if self._data is not None:
            return self._data
        if not self.path.is_file():
            raise ViteError(
                f"Vite manifest not found: {self.path}. Run the Vite build or set "
                "vite.manifest to the generated manifest."
            )
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ViteError(f"Could not read Vite manifest: {exc}") from exc
        if not isinstance(raw, dict):
            raise ViteError("Vite manifest must be a JSON object")
        self._data = {str(key).lstrip("/"): value for key, value in raw.items()}
        return self._data

    def entry(self, entry: str) -> Mapping[str, Any] | None:
        value = self.load().get(_normalize_entry(entry))
        return value if isinstance(value, Mapping) else None

    def clear(self) -> None:
        self._data = None


@dataclass(frozen=True, slots=True)
class ViteEntry:
    entry: str
    file: str
    css: tuple[str, ...] = ()
    imports: tuple[str, ...] = ()
    is_dev: bool = False

    @property
    def js_url(self) -> str:
        return self.file

    @property
    def css_urls(self) -> tuple[str, ...]:
        return self.css


class Vite:
    """Resolve Vite entries and generate safe script/style tags."""

    def __init__(self, config: ViteConfig | None = None) -> None:
        self.config = config or ViteConfig()
        root = Path(self.config.base_path).expanduser().resolve()
        self.manifest = ViteManifest(root / self.config.manifest)
        self._root = root

    @property
    def is_dev(self) -> bool:
        return self.config.is_dev

    @property
    def client_url(self) -> str:
        return f"{self.config.dev_server}/@vite/client"

    @property
    def react_refresh_url(self) -> str:
        return f"{self.config.dev_server}/@react-refresh"

    @classmethod
    def from_project(
        cls,
        base_path: str | Path = ".",
        *,
        mode: Literal["development", "production"] = "production",
        **overrides: Any,
    ) -> Vite:
        values: dict[str, Any] = {
            "base_path": str(Path(base_path).resolve()),
            "mode": mode,
        }
        values.update(overrides)
        return cls(ViteConfig.from_mapping(values))

    def entry(self, entry: str) -> ViteEntry:
        normalized = _normalize_entry(entry)
        if self.is_dev:
            return ViteEntry(
                entry=normalized,
                file=f"{self.config.dev_server}/{normalized}",
                is_dev=True,
            )
        data = self.manifest.entry(normalized)
        if data is None:
            raise ViteError(
                f"Vite entry {entry!r} is not present in {self.manifest.path}. "
                "Check the manifest key or build output."
            )
        file_value = data.get("file")
        if not isinstance(file_value, str) or not file_value:
            raise ViteError(f"Vite manifest entry {entry!r} has no file")
        css_value = data.get("css", [])
        css = tuple(
            f"{self.config.base_url}/{str(item).lstrip('/')}"
            for item in css_value
            if isinstance(item, str)
        )
        imports_value = data.get("imports", [])
        imports = tuple(str(item) for item in imports_value if isinstance(item, str))
        return ViteEntry(
            entry=normalized,
            file=f"{self.config.base_url}/{file_value.lstrip('/')}",
            css=css,
            imports=imports,
        )

    def asset(self, entry: str) -> str:
        return self.entry(entry).file

    def script_tags(self, entry: str, *, nonce: str | None = None) -> Markup:
        resolved = self.entry(entry)
        tags: list[str] = []
        if self.is_dev:
            tags.append(self._script(self.client_url, nonce=nonce))
            if self.config.react_refresh:
                tags.append(self._script(self.react_refresh_url, nonce=nonce))
            tags.append(self._script(resolved.file, nonce=nonce))
        else:
            tags.append(self._script(resolved.file, nonce=nonce))
            for imported in resolved.imports:
                tags.append(self._modulepreload(imported))
        # All URLs and attributes are escaped or generated from the manifest.
        return Markup("".join(tags))  # nosec B704

    def style_tags(self, entry: str, *, nonce: str | None = None) -> Markup:
        resolved = self.entry(entry)
        values: list[str] = []
        for url in resolved.css_urls:
            attributes = f' rel="stylesheet" href="{html.escape(url)}"'
            if nonce:
                attributes += f' nonce="{html.escape(nonce)}"'
            values.append(f"<link{attributes}>")
        # All URLs are generated from the manifest/config and escaped.
        return Markup("".join(values))  # nosec B704

    def tags(self, entry: str, *, nonce: str | None = None) -> Markup:
        # Combines already escaped, trusted tag fragments.
        return Markup(  # nosec B704
            str(self.script_tags(entry, nonce=nonce)) + str(self.style_tags(entry, nonce=nonce))
        )

    def _script(self, url: str, *, nonce: str | None = None) -> str:
        attributes = f' type="module" src="{html.escape(url)}"'
        if nonce:
            attributes += f' nonce="{html.escape(nonce)}"'
        return f"<script{attributes}></script>"

    def _modulepreload(self, entry: str) -> str:
        data = self.manifest.entry(entry)
        if data is None:
            return ""
        file_value = data.get("file")
        if not isinstance(file_value, str):
            return ""
        url = f"{self.config.base_url}/{file_value.lstrip('/')}"
        return f'<link rel="modulepreload" href="{html.escape(url)}">'

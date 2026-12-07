from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from klyro import Config
from klyro_view.exceptions import ViewConfigurationError


def _namespace(config: Config, name: str) -> dict[str, Any]:
    if name not in config:
        return {}
    try:
        return config.namespace(name).to_dict()
    except Exception as exc:
        raise ViewConfigurationError(f"Invalid {name} configuration namespace") from exc


def _bool(value: Any) -> Any:
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "on"}:
            return True
        if lowered in {"0", "false", "no", "off", ""}:
            return False
    return value


class ViewConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    base_path: str = "."
    template_dirs: tuple[str, ...] = ("resources/views",)
    auto_reload: bool = True
    cache_templates: bool = False
    cache_dir: str = "storage/framework/views"
    autoescape: bool = True
    strict_undefined: bool = False
    extensions: tuple[str, ...] = ()
    default_layout: str | None = None

    @field_validator(
        "auto_reload", "cache_templates", "autoescape", "strict_undefined", mode="before"
    )
    @classmethod
    def coerce_bool(cls, value: Any) -> Any:
        return _bool(value)

    @field_validator("autoescape")
    @classmethod
    def require_autoescape(cls, value: bool) -> bool:
        if not value:
            raise ValueError("HTML autoescaping cannot be disabled")
        return value

    @field_validator("template_dirs", "extensions")
    @classmethod
    def normalize_tuple(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(dict.fromkeys(value.strip() for value in values if value.strip()))

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> ViewConfig:
        try:
            return cls.model_validate(dict(values))
        except ValidationError as exc:
            raise ViewConfigurationError(f"Invalid view configuration: {exc}") from exc

    @classmethod
    def from_config(cls, config: Config) -> ViewConfig:
        return cls.from_mapping(_namespace(config, "view"))


class AssetConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    base_path: str = "."
    url_prefix: str = "/static"
    public_dir: str = "public"
    assets_dir: str = "resources/assets"
    build_dir: str = "public/static"
    manifest: str = "public/static/manifest.json"
    cache_max_age: int = Field(default=3600, ge=0)
    vite_dev_server: str | None = None
    vite_manifest: str | None = None

    @field_validator("url_prefix")
    @classmethod
    def normalize_prefix(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized.startswith("/"):
            raise ValueError("asset url_prefix must start with '/'")
        return normalized.rstrip("/") or "/"

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> AssetConfig:
        try:
            return cls.model_validate(dict(values))
        except ValidationError as exc:
            raise ViewConfigurationError(f"Invalid asset configuration: {exc}") from exc

    @classmethod
    def from_config(cls, config: Config) -> AssetConfig:
        return cls.from_mapping(_namespace(config, "assets"))

from __future__ import annotations

import html
import json
from collections.abc import Mapping
from typing import Any

from markupsafe import Markup
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from klyro_view.exceptions import ViewError

__all__ = ["Alpine", "AlpineConfig"]


class AlpineConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    version: str = "3"
    cdn: str = "https://cdn.jsdelivr.net/npm/alpinejs@3.x.x/dist/cdn.min.js"
    defer: bool = True
    nonce: str | None = None

    @field_validator("defer", mode="before")
    @classmethod
    def coerce_bool(cls, value: Any) -> Any:
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"1", "true", "yes", "on"}:
                return True
            if lowered in {"0", "false", "no", "off", ""}:
                return False
        return value

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> AlpineConfig:
        try:
            return cls.model_validate(dict(values))
        except ValidationError as exc:
            raise ViewError(f"Invalid Alpine configuration: {exc}") from exc


class Alpine:
    """Optional Alpine.js helpers; Alpine remains a browser dependency only."""

    def __init__(self, config: AlpineConfig | None = None) -> None:
        self.config = config or AlpineConfig()

    @property
    def script_url(self) -> str:
        return self.config.cdn

    def script_tag(self, *, nonce: str | None = None) -> Markup:
        attributes = f' src="{html.escape(self.script_url)}"'
        if self.config.defer:
            attributes += " defer"
        nonce_value = nonce or self.config.nonce
        if nonce_value:
            attributes += f' nonce="{html.escape(nonce_value)}"'
        # Attributes are escaped and the URL comes from trusted configuration.
        return Markup(f"<script{attributes}></script>")  # nosec B704

    @staticmethod
    def data(value: Any) -> str:
        """Serialize an ``x-data`` value without marking it HTML-safe."""
        try:
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        except (TypeError, ValueError) as exc:
            raise ViewError(f"Alpine data is not JSON serializable: {exc}") from exc

    @staticmethod
    def expression(value: str) -> str:
        """Return a short Alpine expression unchanged for Jinja autoescaping."""
        return value

    @staticmethod
    def cloak() -> Markup:
        return Markup("x-cloak")

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from klyro import Config
from klyro_database.drivers import (
    DatabaseDriver,
    driver_for_url,
    normalize_database_url,
    redacted_url,
)
from klyro_database.exceptions import DatabaseConfigurationError

__all__ = ["ConnectionConfig", "DatabaseConfig"]


def _coerce_bool(value: Any) -> Any:
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
    return value


class ConnectionConfig(BaseModel):
    """Configuration for one named async database connection."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    url: str
    echo: bool = False
    pool_size: int = Field(default=5, gt=0)
    max_overflow: int = Field(default=10, ge=0)
    pool_timeout: float = Field(default=30.0, gt=0)
    pool_recycle: int = Field(default=1800, ge=0)
    query_timeout: float | None = Field(default=30.0, gt=0)
    connect_args: dict[str, Any] = Field(default_factory=dict)

    @field_validator("url")
    @classmethod
    def normalize_url(cls, value: str) -> str:
        return normalize_database_url(value)

    @field_validator("echo", mode="before")
    @classmethod
    def parse_bool(cls, value: Any) -> Any:
        return _coerce_bool(value)

    @property
    def driver(self) -> DatabaseDriver:
        """The Klyro database driver for this connection."""
        return driver_for_url(self.url)

    @property
    def safe_url(self) -> str:
        """The URL with any password removed."""
        return redacted_url(self.url)

    def __repr__(self) -> str:
        return (
            f"ConnectionConfig(url={self.safe_url!r}, driver={self.driver.value!r}, "
            f"echo={self.echo}, pool_size={self.pool_size}, "
            f"max_overflow={self.max_overflow})"
        )


class DatabaseConfig(BaseModel):
    """Validated database settings with named connections."""

    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    default: str = "default"
    connections: dict[str, ConnectionConfig]

    @model_validator(mode="after")
    def validate_default(self) -> DatabaseConfig:
        if not self.connections:
            raise ValueError("At least one database connection is required")
        if self.default not in self.connections:
            raise ValueError(f"Default database connection {self.default!r} is not defined")
        return self

    @property
    def default_connection(self) -> ConnectionConfig:
        """The default connection configuration."""
        return self.connections[self.default]

    def connection(self, name: str | None = None) -> ConnectionConfig:
        """Return a named connection configuration."""
        resolved = self.default if name is None else name
        try:
            return self.connections[resolved]
        except KeyError as exc:
            raise DatabaseConfigurationError(
                f"Unknown database connection {resolved!r}; "
                f"configured: {', '.join(sorted(self.connections))}"
            ) from exc

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> DatabaseConfig:
        """Build settings from a database namespace or legacy flat mapping.

        A mapping with ``connections`` uses the named-connection format. A flat
        mapping containing ``url`` is treated as a single ``default`` connection
        for v0.2 configuration compatibility.
        """
        try:
            return cls._build(values)
        except ValidationError as exc:
            details = "; ".join(
                f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
                for error in exc.errors(include_url=False)
            )
            raise DatabaseConfigurationError(
                f"Invalid database configuration: {details or 'validation failed'}"
            ) from exc

    @classmethod
    def _build(cls, values: Mapping[str, Any]) -> DatabaseConfig:
        if not isinstance(values, Mapping):
            raise DatabaseConfigurationError("Database configuration must be a mapping")
        if "connections" in values:
            raw_connections = values["connections"]
            if not isinstance(raw_connections, Mapping) or not raw_connections:
                raise DatabaseConfigurationError(
                    "database.connections must contain at least one connection"
                )
            connections: dict[str, ConnectionConfig] = {}
            for name, raw in raw_connections.items():
                if not isinstance(name, str) or not name.strip():
                    raise DatabaseConfigurationError(
                        "Database connection names must be non-empty strings"
                    )
                if isinstance(raw, ConnectionConfig):
                    connection = raw
                elif isinstance(raw, Mapping):
                    connection = ConnectionConfig.model_validate(dict(raw))
                else:
                    raise DatabaseConfigurationError(
                        f"Connection {name!r} configuration must be a mapping"
                    )
                connections[name] = connection

            configured_default = values.get("default")
            if configured_default is None:
                default = "default" if "default" in connections else sorted(connections)[0]
            elif not isinstance(configured_default, str):
                raise DatabaseConfigurationError("database.default must be a string")
            else:
                default = configured_default
            return cls(default=default, connections=connections)

        if "url" not in values:
            raise DatabaseConfigurationError(
                "Database configuration requires database.connections or database.url"
            )
        connection_fields = set(ConnectionConfig.model_fields)
        flat = {key: value for key, value in values.items() if key in connection_fields}
        default_value = values.get("default", "default")
        if not isinstance(default_value, str) or not default_value:
            raise DatabaseConfigurationError("database.default must be a non-empty string")
        return cls(
            default=default_value,
            connections={default_value: ConnectionConfig.model_validate(flat)},
        )

    @classmethod
    def from_config(cls, config: Config) -> DatabaseConfig:
        """Load from the application ``database`` configuration namespace."""
        try:
            namespace = config.namespace("database")
        except Exception as exc:
            raise DatabaseConfigurationError("Missing database configuration namespace") from exc
        return cls.from_mapping(namespace.to_dict())

    def __repr__(self) -> str:
        connections = ", ".join(
            f"{name}:{connection.driver.value}" for name, connection in self.connections.items()
        )
        return f"DatabaseConfig(default={self.default!r}, connections={{{connections}}})"

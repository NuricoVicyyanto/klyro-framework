from __future__ import annotations

import os
from collections.abc import Mapping
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Any, TypeVar, overload

from dotenv import dotenv_values

from klyro.exceptions import ConfigurationError
from klyro.secrets import Secret, is_secret_name

__all__ = ["Environment", "EnvironmentProfile"]

_MISSING = object()
_T = TypeVar("_T")

_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
_FALSE_VALUES = frozenset({"0", "false", "no", "off"})


class EnvironmentProfile(StrEnum):
    """Supported application profiles."""

    DEVELOPMENT = "development"
    TESTING = "testing"
    PRODUCTION = "production"


def _normalize_profile(value: str | EnvironmentProfile) -> EnvironmentProfile:
    if isinstance(value, EnvironmentProfile):
        return value
    if not isinstance(value, str):
        raise ConfigurationError("Environment profile must be a string")
    normalized = value.strip().lower()
    try:
        return EnvironmentProfile(normalized)
    except ValueError as exc:
        supported = ", ".join(profile.value for profile in EnvironmentProfile)
        raise ConfigurationError(
            f"Unknown environment profile {value!r}; supported profiles: {supported}"
        ) from exc


def _read_env_file(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    try:
        values = dotenv_values(path)
    except OSError as exc:
        raise ConfigurationError(f"Could not read environment file {path}: {exc}") from exc
    return {key: value or "" for key, value in values.items() if key}


class Environment:
    """An immutable snapshot of environment variables and profile files.

    Load order and precedence (highest first):

    1. The supplied process environment (``os.environ`` by default).
    2. ``.env.{profile}`` beside the base env file.
    3. The base env file (``.env`` by default).

    The process environment is never modified automatically. Call
    :meth:`apply_to_environ` explicitly when configuration modules use
    ``os.getenv``.
    """

    __slots__ = ("_env_file", "_loaded_files", "_profile", "_values")

    def __init__(
        self,
        *,
        profile: str | EnvironmentProfile | None = None,
        env_file: str | Path | None = None,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        source = dict(os.environ) if environ is None else dict(environ)
        for key, value in source.items():
            if not isinstance(key, str) or not isinstance(value, str):
                raise ConfigurationError("Environment variable names and values must be strings")

        base_path = Path(env_file) if env_file is not None else Path.cwd() / ".env"
        if not base_path.is_absolute():
            base_path = Path.cwd() / base_path
        base_path = base_path.resolve()
        base_values = _read_env_file(base_path)

        selected = (
            profile
            if profile is not None
            else (
                source.get("KLYRO_ENV")
                or source.get("APP_ENV")
                or base_values.get("KLYRO_ENV")
                or base_values.get("APP_ENV")
                or EnvironmentProfile.DEVELOPMENT.value
            )
        )
        resolved_profile = _normalize_profile(selected)

        profile_path = base_path.with_name(f"{base_path.name}.{resolved_profile.value}")
        profile_values = _read_env_file(profile_path)

        values = dict(base_values)
        values.update(profile_values)
        values.update(source)

        self._profile = resolved_profile
        self._env_file = base_path
        self._values = values
        self._loaded_files = tuple(path for path in (base_path, profile_path) if path.is_file())

    @property
    def profile(self) -> EnvironmentProfile:
        """The active application profile."""
        return self._profile

    @property
    def env_file(self) -> Path:
        """The resolved base env file path, whether or not it exists."""
        return self._env_file

    @property
    def loaded_files(self) -> tuple[Path, ...]:
        """Env files that were read, in precedence order."""
        return self._loaded_files

    @property
    def values(self) -> Mapping[str, str]:
        """An immutable view of the resolved values."""
        return MappingProxyType(self._values)

    @property
    def is_development(self) -> bool:
        """Whether the development profile is active."""
        return self._profile is EnvironmentProfile.DEVELOPMENT

    @property
    def is_testing(self) -> bool:
        """Whether the testing profile is active."""
        return self._profile is EnvironmentProfile.TESTING

    @property
    def is_production(self) -> bool:
        """Whether the production profile is active."""
        return self._profile is EnvironmentProfile.PRODUCTION

    def has(self, name: str) -> bool:
        """Return whether a variable exists."""
        return name in self._values

    def get(self, name: str, default: str | None = None) -> str | None:
        """Return a raw string value or ``default``."""
        return self._values.get(name, default)

    @overload
    def get_str(self, name: str) -> str: ...

    @overload
    def get_str(self, name: str, default: _T) -> str | _T: ...

    def get_str(self, name: str, default: Any = _MISSING) -> Any:
        """Return a string value, raising when absent."""
        value = self._values.get(name)
        if value is None:
            if default is _MISSING:
                raise ConfigurationError(f"Missing required environment variable: {name}")
            return default
        return value

    @overload
    def get_int(self, name: str) -> int: ...

    @overload
    def get_int(self, name: str, default: _T) -> int | _T: ...

    def get_int(self, name: str, default: Any = _MISSING) -> Any:
        """Return an integer value, parsing numeric strings."""
        raw = self._values.get(name)
        if raw is None:
            if default is _MISSING:
                raise ConfigurationError(f"Missing required environment variable: {name}")
            return default
        try:
            return int(raw)
        except ValueError as exc:
            raise ConfigurationError(
                f"Environment variable {name!r} must be an integer, got {raw!r}"
            ) from exc

    @overload
    def get_float(self, name: str) -> float: ...

    @overload
    def get_float(self, name: str, default: _T) -> float | _T: ...

    def get_float(self, name: str, default: Any = _MISSING) -> Any:
        """Return a float value, parsing numeric strings."""
        raw = self._values.get(name)
        if raw is None:
            if default is _MISSING:
                raise ConfigurationError(f"Missing required environment variable: {name}")
            return default
        try:
            return float(raw)
        except ValueError as exc:
            raise ConfigurationError(
                f"Environment variable {name!r} must be a float, got {raw!r}"
            ) from exc

    @overload
    def get_bool(self, name: str) -> bool: ...

    @overload
    def get_bool(self, name: str, default: _T) -> bool | _T: ...

    def get_bool(self, name: str, default: Any = _MISSING) -> Any:
        """Return a boolean value."""
        raw = self._values.get(name)
        if raw is None:
            if default is _MISSING:
                raise ConfigurationError(f"Missing required environment variable: {name}")
            return default
        normalized = raw.strip().lower()
        if normalized in _TRUE_VALUES:
            return True
        if normalized in _FALSE_VALUES:
            return False
        raise ConfigurationError(f"Environment variable {name!r} must be a boolean, got {raw!r}")

    def get_secret(self, name: str, default: str | None = None) -> Secret | None:
        """Return a masked secret value, or ``None`` when absent and no default."""
        value = self._values.get(name)
        if value is None:
            return None if default is None else Secret(default)
        return Secret(value)

    def require(self, name: str) -> str:
        """Return a non-empty required variable."""
        value = self._values.get(name)
        if value is None or not value.strip():
            raise ConfigurationError(f"Missing required environment variable: {name}")
        return value

    def require_secret(self, name: str) -> Secret:
        """Return a non-empty required secret."""
        return Secret(self.require(name))

    def redacted(self) -> dict[str, str]:
        """Return all values with secret-named variables masked."""
        return {
            name: ("**********" if is_secret_name(name) else value)
            for name, value in self._values.items()
        }

    def apply_to_environ(self, *, override: bool = False) -> None:
        """Explicitly copy values into ``os.environ``.

        By default existing process variables win. Set ``override=True`` only
        when the loaded environment must replace the process environment.
        """
        for name, value in self._values.items():
            if override or name not in os.environ:
                os.environ[name] = value

    def __repr__(self) -> str:
        return (
            f"Environment(profile={self._profile.value!r}, "
            f"keys={len(self._values)}, env_file={str(self._env_file)!r})"
        )

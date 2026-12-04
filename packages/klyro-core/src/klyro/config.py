from __future__ import annotations

import copy
from collections.abc import Iterator, Mapping
from typing import Any, TypeVar, overload

from klyro.exceptions import ConfigurationError
from klyro.secrets import Secret, is_secret_name

__all__ = ["Config"]

_MISSING = object()
_T = TypeVar("_T")
ConfigValueType = type[Any] | tuple[type[Any], ...]

_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
_FALSE_VALUES = frozenset({"0", "false", "no", "off"})


def _validate_keys(values: Mapping[str, Any], *, prefix: str = "") -> None:
    for key, value in values.items():
        if not isinstance(key, str) or not key:
            raise ConfigurationError(f"Configuration keys must be non-empty strings: {key!r}")
        if "." in key:
            raise ConfigurationError(
                f"Configuration keys cannot contain dots ({prefix + key!r}); nest values instead"
            )
        if isinstance(value, Mapping):
            _validate_keys(value, prefix=f"{prefix}{key}.")


def _deep_merge(base: dict[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        existing = result.get(key)
        if isinstance(existing, dict) and isinstance(value, Mapping):
            result[key] = _deep_merge(existing, value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _redact(values: Mapping[str, Any]) -> dict[str, Any]:
    redacted: dict[str, Any] = {}
    for key, value in values.items():
        if is_secret_name(key):
            redacted[key] = "**********"
        elif isinstance(value, Mapping):
            redacted[key] = _redact(value)
        else:
            redacted[key] = copy.deepcopy(value)
    return redacted


class Config(Mapping[str, Any]):
    """An immutable nested mapping with dotted lookups.

    Examples:
        >>> config = Config({"app": {"name": "Klyro", "debug": False}})
        >>> config.get_str("app.name")
        'Klyro'
        >>> Config().get_bool("app.debug", False)
        False

    Keys may not contain dots; use nested mappings instead. Values returned by
    lookups are defensive deep copies, so callers cannot mutate the config.
    """

    __slots__ = ("_values",)

    def __init__(self, values: Mapping[str, Any] | None = None) -> None:
        raw = {} if values is None else values
        if not isinstance(raw, Mapping):
            raise ConfigurationError("Config values must be a mapping")
        _validate_keys(raw)
        self._values: dict[str, Any] = copy.deepcopy(dict(raw))

    def _lookup(self, key: str) -> Any:
        if not isinstance(key, str) or not key:
            return _MISSING
        current: Any = self._values
        for part in key.split("."):
            if not isinstance(current, Mapping):
                return _MISSING
            if part not in current:
                return _MISSING
            current = current[part]
        return current

    def get(self, key: str, default: Any = None) -> Any:
        """Return a dotted value or ``default`` when absent."""
        value = self._lookup(key)
        if value is _MISSING:
            return default
        return copy.deepcopy(value)

    @overload
    def get_str(self, key: str) -> str: ...

    @overload
    def get_str(self, key: str, default: _T) -> str | _T: ...

    def get_str(self, key: str, default: Any = _MISSING) -> Any:
        """Return a string value, raising when absent or mistyped."""
        value = self._lookup(key)
        if value is _MISSING:
            if default is _MISSING:
                raise ConfigurationError(f"Missing required string configuration: {key!r}")
            return default
        if not isinstance(value, str):
            raise ConfigurationError(
                f"Configuration {key!r} must be a string, got {type(value).__name__}"
            )
        return value

    @overload
    def get_int(self, key: str) -> int: ...

    @overload
    def get_int(self, key: str, default: _T) -> int | _T: ...

    def get_int(self, key: str, default: Any = _MISSING) -> Any:
        """Return an integer value, parsing numeric strings."""
        value = self._lookup(key)
        if value is _MISSING:
            if default is _MISSING:
                raise ConfigurationError(f"Missing required integer configuration: {key!r}")
            return default
        if isinstance(value, bool):
            raise ConfigurationError(f"Configuration {key!r} must be an integer, got bool")
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            try:
                return int(value)
            except ValueError as exc:
                raise ConfigurationError(
                    f"Configuration {key!r} must be an integer, got {value!r}"
                ) from exc
        raise ConfigurationError(
            f"Configuration {key!r} must be an integer, got {type(value).__name__}"
        )

    @overload
    def get_bool(self, key: str) -> bool: ...

    @overload
    def get_bool(self, key: str, default: _T) -> bool | _T: ...

    def get_bool(self, key: str, default: Any = _MISSING) -> Any:
        """Return a boolean value.

        Native booleans, ``0``/``1``, and the case-insensitive strings
        ``true``/``false``, ``yes``/``no``, ``on``/``off``, ``1``/``0`` are
        accepted. Any other value raises :class:`ConfigurationError`.
        """
        value = self._lookup(key)
        if value is _MISSING:
            if default is _MISSING:
                raise ConfigurationError(f"Missing required boolean configuration: {key!r}")
            return default
        if isinstance(value, bool):
            return value
        if isinstance(value, int) and value in (0, 1):
            return bool(value)
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in _TRUE_VALUES:
                return True
            if normalized in _FALSE_VALUES:
                return False
        raise ConfigurationError(f"Configuration {key!r} must be a boolean, got {value!r}")

    @overload
    def get_float(self, key: str) -> float: ...

    @overload
    def get_float(self, key: str, default: _T) -> float | _T: ...

    def get_float(self, key: str, default: Any = _MISSING) -> Any:
        """Return a float value, parsing numeric strings."""
        value = self._lookup(key)
        if value is _MISSING:
            if default is _MISSING:
                raise ConfigurationError(f"Missing required float configuration: {key!r}")
            return default
        if isinstance(value, bool):
            raise ConfigurationError(f"Configuration {key!r} must be a float, got bool")
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value)
            except ValueError as exc:
                raise ConfigurationError(
                    f"Configuration {key!r} must be a float, got {value!r}"
                ) from exc
        raise ConfigurationError(
            f"Configuration {key!r} must be a float, got {type(value).__name__}"
        )

    def namespace(self, name: str) -> Config:
        """Return a nested mapping as its own config namespace.

        Raises:
            ConfigurationError: When the namespace is missing or is not a mapping.
        """
        value = self._lookup(name)
        if value is _MISSING:
            raise ConfigurationError(f"Missing configuration namespace: {name!r}")
        if not isinstance(value, Mapping):
            raise ConfigurationError(f"Configuration namespace {name!r} is not a mapping")
        return Config(value)

    def validate(self, required: Mapping[str, ConfigValueType]) -> Config:
        """Validate required dotted keys and their runtime types.

        Returns the same config for fluent use. Missing keys, non-matching
        types, and invalid requirement specifications raise
        :class:`ConfigurationError`.
        """
        for key, expected in required.items():
            if not isinstance(key, str) or not key:
                raise ConfigurationError("Required configuration keys must be non-empty strings")
            if not isinstance(expected, type) and not (
                isinstance(expected, tuple)
                and expected
                and all(isinstance(item, type) for item in expected)
            ):
                raise ConfigurationError(
                    f"Expected type for configuration {key!r} must be a type or tuple of types"
                )
            value = self._lookup(key)
            if value is _MISSING:
                raise ConfigurationError(f"Missing required configuration: {key!r}")
            if not isinstance(value, expected):
                raise ConfigurationError(
                    f"Configuration {key!r} must be {expected!r}, got {type(value).__name__}"
                )
        return self

    def get_secret(self, key: str, default: str | None = None) -> Secret | None:
        """Return a masked secret value, or ``None`` when absent and no default."""
        value = self._lookup(key)
        if value is _MISSING:
            return None if default is None else Secret(default)
        if not isinstance(value, str):
            raise ConfigurationError(f"Configuration {key!r} must be a string secret")
        return Secret(value)

    def redacted(self) -> dict[str, Any]:
        """Return a deep copy with secret-named keys masked."""
        return _redact(copy.deepcopy(self._values))

    def merge(self, *overrides: Mapping[str, Any]) -> Config:
        """Return a new config with nested mappings deep-merged."""
        merged = copy.deepcopy(self._values)
        for override in overrides:
            if not isinstance(override, Mapping):
                raise ConfigurationError("Config overrides must be mappings")
            _validate_keys(override)
            merged = _deep_merge(merged, override)
        return Config(merged)

    def to_dict(self) -> dict[str, Any]:
        """Return a deep copy of the configuration as a plain dictionary."""
        return copy.deepcopy(self._values)

    def __getitem__(self, key: str) -> Any:
        value = self._lookup(key)
        if value is _MISSING:
            raise KeyError(key)
        return copy.deepcopy(value)

    def __iter__(self) -> Iterator[str]:
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def __contains__(self, key: object) -> bool:
        return isinstance(key, str) and self._lookup(key) is not _MISSING

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Config):
            return self._values == other._values
        if isinstance(other, Mapping):
            return self._values == dict(other)
        return NotImplemented

    def __repr__(self) -> str:
        return f"Config({self.redacted()!r})"

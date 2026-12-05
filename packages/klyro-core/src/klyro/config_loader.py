from __future__ import annotations

import copy
import keyword
import sys
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import Any

from klyro.config import Config
from klyro.environment import Environment, EnvironmentProfile
from klyro.exceptions import ConfigurationError

__all__ = ["ConfigurationLoader"]

RequiredConfig = Mapping[str, type[Any] | tuple[type[Any], ...]]


def _deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(dict(base))
    for key, value in override.items():
        current = result.get(key)
        if isinstance(current, dict) and isinstance(value, Mapping):
            result[key] = _deep_merge(current, value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _normalize_profile(value: str | EnvironmentProfile) -> EnvironmentProfile:
    if isinstance(value, EnvironmentProfile):
        return value
    try:
        return EnvironmentProfile(value.strip().lower())
    except (AttributeError, ValueError) as exc:
        supported = ", ".join(profile.value for profile in EnvironmentProfile)
        raise ConfigurationError(
            f"Unknown environment profile {value!r}; supported profiles: {supported}"
        ) from exc


class ConfigurationLoader:
    """Load Python config modules into namespace-scoped :class:`Config`.

    Each non-private ``config/<namespace>.py`` module must expose a ``CONFIG``
    mapping. The mapping becomes the contents of that namespace. An optional
    ``ENVIRONMENTS`` mapping may provide deep per-profile overlays:

    .. code-block:: python

        CONFIG = {"name": "Klyro", "debug": "false"}
        ENVIRONMENTS = {"production": {"debug": "false"}}

    Loader instances cache one result. The cache is local to the instance and
    can be cleared explicitly.
    """

    __slots__ = ("_cache", "_cache_enabled", "_directory", "_profile", "_required")

    def __init__(
        self,
        directory: str | Path,
        *,
        environment: Environment | None = None,
        profile: str | EnvironmentProfile | None = None,
        required: RequiredConfig | None = None,
        cache: bool = True,
    ) -> None:
        if environment is not None and profile is not None:
            raise ConfigurationError("Pass either environment or profile, not both")
        self._directory = Path(directory)
        if environment is not None:
            self._profile = environment.profile
        elif profile is not None:
            self._profile = _normalize_profile(profile)
        else:
            self._profile = EnvironmentProfile.DEVELOPMENT
        self._required: dict[str, type[Any] | tuple[type[Any], ...]] = dict(required or {})
        self._cache_enabled = cache
        self._cache: Config | None = None

    @property
    def directory(self) -> Path:
        """The configuration directory."""
        return self._directory

    @property
    def profile(self) -> EnvironmentProfile:
        """The profile used for ``ENVIRONMENTS`` overlays."""
        return self._profile

    def load(self) -> Config:
        """Load, namespace, validate, and optionally cache the configuration."""
        if self._cache_enabled and self._cache is not None:
            return self._cache

        directory = self._directory
        if not directory.is_dir():
            raise ConfigurationError(f"Configuration directory does not exist: {directory}")

        files = sorted(
            path
            for path in directory.glob("*.py")
            if path.is_file() and not path.name.startswith("_") and path.name != "__init__.py"
        )
        if not files:
            raise ConfigurationError(f"No configuration modules found in {directory}")

        namespaces: dict[str, Any] = {}
        for path in files:
            namespace = path.stem
            if not namespace.isidentifier() or keyword.iskeyword(namespace):
                raise ConfigurationError(
                    f"Configuration module {path.name!r} must have a valid namespace name"
                )
            namespaces[namespace] = self._load_module(path, namespace)

        config = Config(namespaces).validate(self._required)
        if self._cache_enabled:
            self._cache = config
        return config

    def clear_cache(self) -> None:
        """Discard the cached configuration, if any."""
        self._cache = None

    def _load_module(self, path: Path, namespace: str) -> dict[str, Any]:
        module_name = f"_klyro_config_{id(self):x}_{namespace}"
        try:
            source = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ConfigurationError(f"Could not read configuration module {path}: {exc}") from exc

        module = ModuleType(module_name)
        module.__file__ = str(path)
        sys.modules[module_name] = module
        try:
            code = compile(source, str(path), "exec")
            # Config modules are trusted application source, not user input.
            exec(code, module.__dict__)  # nosec B102
        except Exception as exc:
            raise ConfigurationError(
                f"Configuration module {path} failed to import: {type(exc).__name__}: {exc}"
            ) from exc
        finally:
            sys.modules.pop(module_name, None)

        contents = self._namespace_contents(module, path)
        overlay = self._environment_overlay(module, path)
        return _deep_merge(contents, overlay)

    @staticmethod
    def _namespace_contents(module: ModuleType, path: Path) -> dict[str, Any]:
        if not hasattr(module, "CONFIG"):
            raise ConfigurationError(f"Configuration module {path} must define a CONFIG mapping")
        contents = module.CONFIG
        if not isinstance(contents, Mapping):
            raise ConfigurationError(
                f"CONFIG in {path} must be a mapping, got {type(contents).__name__}"
            )
        return copy.deepcopy(dict(contents))

    def _environment_overlay(self, module: ModuleType, path: Path) -> dict[str, Any]:
        if not hasattr(module, "ENVIRONMENTS"):
            return {}
        environments = module.ENVIRONMENTS
        if not isinstance(environments, Mapping):
            raise ConfigurationError(
                f"ENVIRONMENTS in {path} must be a mapping of profile to mapping"
            )
        overlay = environments.get(self._profile.value, {})
        if not isinstance(overlay, Mapping):
            raise ConfigurationError(
                f"Environment overlay {self._profile.value!r} in {path} must be a mapping"
            )
        return copy.deepcopy(dict(overlay))

    def __repr__(self) -> str:
        return (
            f"ConfigurationLoader(directory={str(self._directory)!r}, "
            f"profile={self._profile.value!r}, cached={self._cache is not None})"
        )

from __future__ import annotations

import asyncio
import importlib.metadata
import os
import sys
from collections.abc import AsyncIterator, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from klyro import Application, __version__
from klyro_database import DatabaseConfig, DatabaseManager
from klyro_infrastructure import CacheManager, QueueManager, StorageConfig, StorageManager
from klyro_security.config import SecurityConfig

__all__ = ["CheckResult", "Doctor", "DoctorReport", "validate_production_config"]

Status = Literal["ok", "warning", "error"]
_DISTRIBUTIONS = (
    "klyro-core",
    "klyro-cli",
    "klyro-database",
    "klyro-infrastructure",
    "klyro-security",
    "klyro-view",
    "klyro-api",
    "klyro-vite",
)


@dataclass(frozen=True, slots=True)
class CheckResult:
    name: str
    status: Status
    message: str
    hint: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        """Return a stable, JSON-serializable representation."""
        return {
            "name": self.name,
            "status": self.status,
            "message": self.message,
            "hint": self.hint,
        }


@dataclass(frozen=True, slots=True)
class DoctorReport:
    checks: tuple[CheckResult, ...]

    @property
    def exit_code(self) -> int:
        return 1 if any(check.status == "error" for check in self.checks) else 0

    @property
    def errors(self) -> tuple[CheckResult, ...]:
        return tuple(check for check in self.checks if check.status == "error")

    def render(self) -> str:
        symbols = {"ok": "OK", "warning": "WARN", "error": "FAIL"}
        lines = [
            f"[{symbols[check.status]}] {check.name}: {check.message}"
            + (f" - {check.hint}" if check.hint else "")
            for check in self.checks
        ]
        return "\n".join(lines)

    def to_dict(self) -> dict[str, object]:
        """Return a stable, JSON-serializable report."""
        return {
            "exit_code": self.exit_code,
            "checks": [check.to_dict() for check in self.checks],
        }


class Doctor:
    """Actionable environment, dependency, and service diagnostics."""

    def __init__(
        self,
        app: Application | None = None,
        *,
        project_root: str | Path | None = None,
        production: bool = False,
    ) -> None:
        self.app = app
        self.project_root = Path.cwd() if project_root is None else Path(project_root)
        self.production = production

    async def run(self) -> DoctorReport:
        checks: list[CheckResult] = [self._python(), self._version()]
        checks.extend(self._dependencies())
        if self.app is not None:
            checks.extend(self._environment())
            checks.extend(self._config())
            async for check in self._services():
                checks.append(check)
        checks.append(self._project())
        if self.production and self.app is not None:
            checks.extend(validate_production_config(self.app))
        return DoctorReport(tuple(checks))

    def _python(self) -> CheckResult:
        version = sys.version_info
        if version >= (3, 11):
            return CheckResult("Python", "ok", f"{version.major}.{version.minor}.{version.micro}")
        return CheckResult(
            "Python",
            "error",
            f"{version.major}.{version.minor}.{version.micro}",
            "Klyro requires Python 3.11+",
        )

    def _version(self) -> CheckResult:
        return CheckResult("Klyro", "ok", __version__)

    def _dependencies(self) -> Iterable[CheckResult]:
        for distribution in _DISTRIBUTIONS:
            try:
                version = importlib.metadata.version(distribution)
            except importlib.metadata.PackageNotFoundError:
                yield CheckResult(
                    f"Dependency {distribution}",
                    "warning",
                    "not installed",
                    f"install {distribution}",
                )
            else:
                yield CheckResult(f"Dependency {distribution}", "ok", version)

    def _environment(self) -> Iterable[CheckResult]:
        environment = self.app.environment if self.app is not None else None
        profile = None if environment is None else environment.profile.value
        yield CheckResult("Environment", "ok", profile or "not configured")
        if self.app is not None and profile == "production" and self.app.debug:
            yield CheckResult(
                "Production debug",
                "error",
                "debug is enabled",
                "set APP_DEBUG=false in production",
            )

    def _config(self) -> Iterable[CheckResult]:
        if self.app is None:
            return
        for key in ("app.name", "server.host", "server.port"):
            if key not in self.app.config:
                yield CheckResult(
                    f"Config {key}", "warning", "missing", "define the configuration key"
                )
            else:
                yield CheckResult(f"Config {key}", "ok", "configured")
        values = self.app.config.to_dict()
        security = values.get("security", {})
        session = security.get("session", {}) if isinstance(security, dict) else {}
        if session.get("cookie_secure") in {False, "false", "False"} and not (
            self.app.environment is not None and self.app.environment.is_production
        ):
            yield CheckResult(
                "Session cookie",
                "warning",
                "Secure cookie disabled outside production",
                "enable secure cookies for HTTPS deployments",
            )
        hosts = security.get("trusted_hosts", ()) if isinstance(security, dict) else ()
        if not hosts:
            yield CheckResult(
                "Trusted hosts",
                "warning",
                "not configured",
                "set trusted hosts for production",
            )

    async def _services(self) -> AsyncIterator[CheckResult]:
        if self.app is None:
            return
        container = self.app.container
        database = container.resolve(DatabaseManager) if container.has(DatabaseManager) else None
        if database is not None:
            try:
                results = await database.health_check_all()
                for result in results:
                    yield CheckResult(
                        f"Database {result.connection}",
                        "ok" if result.healthy else "error",
                        (
                            f"{result.driver.value}: "
                            f"{'healthy' if result.healthy else result.error or 'failed'}"
                        ),
                    )
            except Exception as exc:
                yield CheckResult("Database", "error", type(exc).__name__, "check DATABASE_URL")
        cache = container.resolve(CacheManager) if container.has(CacheManager) else None
        if cache is not None:
            try:
                health = await cache.health()
                yield CheckResult(
                    "Cache",
                    "ok" if all(health.values()) else "error",
                    ", ".join(
                        f"{name}={'ok' if value else 'fail'}" for name, value in health.items()
                    ),
                )
            except Exception as exc:
                yield CheckResult("Cache", "error", type(exc).__name__, "check cache configuration")
        queue = container.resolve(QueueManager) if container.has(QueueManager) else None
        if queue is not None:
            try:
                size = await queue.size()
                yield CheckResult("Queue", "ok", f"{size} pending job(s)")
            except Exception as exc:
                yield CheckResult("Queue", "error", type(exc).__name__, "check queue configuration")
        storage = container.resolve(StorageManager) if container.has(StorageManager) else None
        if storage is not None:
            try:
                health = await storage.health()
                yield CheckResult(
                    "Storage",
                    "ok" if all(health.values()) else "error",
                    ", ".join(
                        f"{name}={'ok' if value else 'fail'}" for name, value in health.items()
                    ),
                )
            except Exception as exc:
                yield CheckResult(
                    "Storage", "error", type(exc).__name__, "check storage configuration"
                )
            for name, disk in storage.config.disks.items():
                if disk.driver == "local":
                    root = await asyncio.to_thread(_expand_path, disk.root)
                    exists = await asyncio.to_thread(root.exists)
                    writable = await asyncio.to_thread(_is_writable, root)
                    if not exists:
                        yield CheckResult(
                            f"Storage permissions {name}",
                            "warning",
                            f"{root} does not exist yet",
                            "it is created on application startup",
                        )
                    else:
                        yield CheckResult(
                            f"Storage permissions {name}",
                            "ok" if writable else "error",
                            str(root),
                            None if writable else "grant write access",
                        )

    def _project(self) -> CheckResult:
        if (self.project_root / "pyproject.toml").is_file():
            return CheckResult("Project", "ok", str(self.project_root))
        return CheckResult(
            "Project",
            "warning",
            f"no pyproject.toml in {self.project_root}",
            "run from a Klyro project root",
        )


def _expand_path(value: str) -> Path:
    return Path(value).expanduser()


def _is_writable(path: Path) -> bool:
    return path.is_dir() and os.access(path, os.W_OK)


def validate_production_config(app: Application) -> tuple[CheckResult, ...]:
    """Validate production-critical settings without exposing secret values."""
    checks: list[CheckResult] = []
    environment = app.environment
    profile = "unknown" if environment is None else environment.profile.value
    checks.append(
        CheckResult(
            "Production environment",
            "ok" if profile == "production" else "error",
            profile,
            None if profile == "production" else "set APP_ENV=production",
        )
    )
    checks.append(
        CheckResult(
            "Production debug",
            "ok" if not app.debug else "error",
            "disabled" if not app.debug else "enabled",
            None if not app.debug else "set APP_DEBUG=false",
        )
    )
    key = app.config.get("app.key", None)
    weak_keys = {None, "", "change-me", "changeme", "secret", "development"}
    checks.append(
        CheckResult(
            "Application key",
            "ok" if key not in weak_keys else "error",
            "configured" if key not in weak_keys else "missing or weak",
            None if key not in weak_keys else "set a strong APP_KEY from a secret manager",
        )
    )
    try:
        security = SecurityConfig.from_config(app.config)
    except Exception:
        checks.append(
            CheckResult(
                "Security configuration",
                "error",
                "invalid",
                "fix the security configuration namespace",
            )
        )
        return tuple(checks)
    checks.append(
        CheckResult(
            "CSRF",
            "ok" if security.csrf.enabled else "error",
            "enabled" if security.csrf.enabled else "disabled",
            None if security.csrf.enabled else "enable security.csrf",
        )
    )
    checks.append(
        CheckResult(
            "Rate limiting",
            "ok" if security.rate_limit.enabled else "error",
            "enabled" if security.rate_limit.enabled else "disabled",
            None if security.rate_limit.enabled else "enable security.rate_limit",
        )
    )
    checks.append(
        CheckResult(
            "Trusted hosts",
            "ok" if security.trusted_hosts else "error",
            f"{len(security.trusted_hosts)} configured" if security.trusted_hosts else "missing",
            None if security.trusted_hosts else "configure explicit trusted_hosts",
        )
    )
    if security.cors.allow_credentials and "*" in security.cors.allowed_origins:
        checks.append(
            CheckResult(
                "CORS",
                "error",
                "wildcard origin with credentials",
                "use explicit origins with credentials",
            )
        )
    else:
        checks.append(CheckResult("CORS", "ok", "credential policy valid"))
    checks.append(
        CheckResult(
            "Session cookie",
            "ok" if security.session.cookie_secure else "error",
            "Secure" if security.session.cookie_secure else "Secure flag disabled",
            None if security.session.cookie_secure else "enable security.session.cookie_secure",
        )
    )
    checks.append(
        CheckResult(
            "Session HttpOnly",
            "ok" if security.session.cookie_httponly else "error",
            "HttpOnly" if security.session.cookie_httponly else "HttpOnly disabled",
            None if security.session.cookie_httponly else "enable security.session.cookie_httponly",
        )
    )
    if security.session.driver == "memory":
        checks.append(
            CheckResult(
                "Shared sessions",
                "warning",
                "memory sessions are process-local",
                "use security.session.driver=redis for multiple processes",
            )
        )
    else:
        checks.append(CheckResult("Shared sessions", "ok", security.session.driver))
    if security.rate_limit.driver == "memory":
        checks.append(
            CheckResult(
                "Shared rate limits",
                "warning",
                "memory rate limits are process-local",
                "use security.rate_limit.driver=redis for multiple processes",
            )
        )
    else:
        checks.append(CheckResult("Shared rate limits", "ok", security.rate_limit.driver))

    try:
        database = DatabaseConfig.from_config(app.config)
    except Exception:
        checks.append(
            CheckResult(
                "Database connection",
                "error",
                "missing or invalid",
                "configure a valid database connections mapping",
            )
        )
    else:
        connection = database.default_connection
        if connection.driver.value == "sqlite" and profile == "production":
            checks.append(
                CheckResult(
                    "Database connection",
                    "warning",
                    f"{database.default}: SQLite",
                    "use PostgreSQL/MySQL for multi-process production deployments",
                )
            )
        else:
            checks.append(
                CheckResult(
                    "Database connection",
                    "ok",
                    f"{database.default}: {connection.driver.value}",
                )
            )

    storage_values = app.config.get("storage", None)
    if not isinstance(storage_values, Mapping) or not storage_values:
        checks.append(
            CheckResult(
                "Storage",
                "warning",
                "not configured",
                "configure a storage disk if the application accepts uploads",
            )
        )
    else:
        try:
            storage = StorageConfig.from_mapping(storage_values)
        except Exception:
            checks.append(
                CheckResult(
                    "Storage",
                    "error",
                    "invalid configuration",
                    "fix the storage namespace or remove it",
                )
            )
        else:
            if storage.default not in storage.disks:
                checks.append(
                    CheckResult(
                        "Storage",
                        "error",
                        f"default disk {storage.default!r} is not defined",
                        "set storage.default to a configured disk",
                    )
                )
            else:
                checks.append(
                    CheckResult(
                        "Storage",
                        "ok",
                        f"default disk {storage.default}",
                    )
                )

    observability = app.config.get("observability", None)
    if not isinstance(observability, Mapping) or not observability:
        checks.append(
            CheckResult(
                "Observability",
                "warning",
                "not configured",
                "configure JSON logging and request middleware for production",
            )
        )
    else:
        json_logging = _config_bool(observability.get("json_logging", False))
        request_middleware = _config_bool(observability.get("request_middleware", False))
        if not json_logging:
            checks.append(
                CheckResult(
                    "Observability logging",
                    "warning",
                    "JSON logging disabled",
                    "enable observability.json_logging for structured logs",
                )
            )
        else:
            checks.append(CheckResult("Observability logging", "ok", "JSON"))
        checks.append(
            CheckResult(
                "Observability middleware",
                "ok" if request_middleware else "warning",
                "enabled" if request_middleware else "disabled",
                None if request_middleware else "enable observability.request_middleware",
            )
        )
    return tuple(checks)


def _config_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)

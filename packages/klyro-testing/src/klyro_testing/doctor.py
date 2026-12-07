from __future__ import annotations

import asyncio
import importlib.metadata
import os
import sys
from collections.abc import AsyncIterator, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from klyro import Application, __version__
from klyro_database import DatabaseManager
from klyro_infrastructure import CacheManager, QueueManager, StorageManager

__all__ = ["CheckResult", "Doctor", "DoctorReport"]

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
            + (f" — {check.hint}" if check.hint else "")
            for check in self.checks
        ]
        return "\n".join(lines)


class Doctor:
    """Actionable environment, dependency, and service diagnostics."""

    def __init__(
        self, app: Application | None = None, *, project_root: str | Path | None = None
    ) -> None:
        self.app = app
        self.project_root = Path.cwd() if project_root is None else Path(project_root)

    async def run(self) -> DoctorReport:
        checks: list[CheckResult] = [self._python(), self._version()]
        checks.extend(self._dependencies())
        if self.app is not None:
            checks.extend(self._environment())
            checks.extend(self._config())
            async for check in self._services():
                checks.append(check)
        checks.append(self._project())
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

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from klyro import Config, Environment
from klyro_database.config import ConnectionConfig, DatabaseConfig
from klyro_database.drivers import (
    DatabaseDriver,
    build_connect_args,
    is_memory_sqlite,
    validate_driver_available,
)
from klyro_database.exceptions import DatabaseConnectionError, DatabaseError
from klyro_database.session import DatabaseSession

__all__ = ["DatabaseManager", "HealthCheckResult"]


@dataclass(frozen=True, slots=True)
class HealthCheckResult:
    """Result of a connection health check."""

    connection: str
    driver: DatabaseDriver
    healthy: bool
    error: str | None = None


def _sqlite_foreign_keys(engine: AsyncEngine) -> None:
    @event.listens_for(engine.sync_engine, "connect")
    def _enable_foreign_keys(dbapi_connection: Any, connection_record: Any) -> None:
        del connection_record
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.execute("PRAGMA journal_mode=WAL")
        finally:
            cursor.close()


class DatabaseManager:
    """Manage named async database connections for one application.

    Engines and session factories are instance-local and created lazily. The
    manager never exposes a global session; every context creates its own
    ``AsyncSession``.
    """

    __slots__ = (
        "_closed",
        "_config",
        "_engine_options",
        "_engines",
        "_environment",
        "_health_check_on_startup",
        "_sessionmakers",
        "_started",
    )

    def __init__(
        self,
        config: DatabaseConfig,
        *,
        environment: Environment | None = None,
        health_check_on_startup: bool = False,
    ) -> None:
        self._config = config
        self._environment = environment
        self._health_check_on_startup = health_check_on_startup
        self._engines: dict[str, AsyncEngine] = {}
        self._sessionmakers: dict[str, async_sessionmaker[AsyncSession]] = {}
        self._closed = False
        self._started = False

    @classmethod
    def from_config(
        cls,
        config: Config | Mapping[str, Any],
        *,
        environment: Environment | None = None,
        health_check_on_startup: bool = False,
    ) -> DatabaseManager:
        """Build a manager from application config or a database mapping."""
        database_config = (
            DatabaseConfig.from_config(config)
            if isinstance(config, Config)
            else DatabaseConfig.from_mapping(config)
        )
        return cls(
            database_config,
            environment=environment,
            health_check_on_startup=health_check_on_startup,
        )

    @property
    def config(self) -> DatabaseConfig:
        """Validated database settings."""
        return self._config

    @property
    def environment(self) -> Environment | None:
        """The application environment supplied at construction."""
        return self._environment

    @property
    def is_closed(self) -> bool:
        """Whether the manager has been closed."""
        return self._closed

    @property
    def connection_names(self) -> tuple[str, ...]:
        """Configured connection names."""
        return tuple(self._config.connections)

    def connection(self, name: str | None = None) -> ConnectionConfig:
        """Return one connection configuration."""
        return self._config.connection(name)

    def engine(self, name: str | None = None) -> AsyncEngine:
        """Return the lazily-created async engine for a named connection."""
        self._ensure_open()
        resolved = self._config.default if name is None else name
        existing = self._engines.get(resolved)
        if existing is not None:
            return existing

        connection = self._config.connection(resolved)
        driver = validate_driver_available(connection.url)
        options: dict[str, Any] = {
            "echo": connection.echo,
            "pool_pre_ping": True,
            "connect_args": build_connect_args(
                connection.url,
                query_timeout=connection.query_timeout,
                connect_args=connection.connect_args,
            ),
        }
        if driver is DatabaseDriver.SQLITE and is_memory_sqlite(connection.url):
            options["poolclass"] = StaticPool
        else:
            options.update(
                {
                    "pool_size": connection.pool_size,
                    "max_overflow": connection.max_overflow,
                    "pool_timeout": connection.pool_timeout,
                    "pool_recycle": connection.pool_recycle,
                }
            )
        try:
            engine = create_async_engine(connection.url, **options)
        except Exception as exc:
            raise DatabaseConnectionError(
                f"Could not create database engine for connection {resolved!r}: "
                f"{type(exc).__name__}"
            ) from exc
        if driver is DatabaseDriver.SQLITE:
            _sqlite_foreign_keys(engine)
        self._engines[resolved] = engine
        return engine

    def _sessionmaker(self, name: str) -> async_sessionmaker[AsyncSession]:
        existing = self._sessionmakers.get(name)
        if existing is not None:
            return existing
        maker = async_sessionmaker(
            self.engine(name),
            expire_on_commit=False,
            autoflush=True,
        )
        self._sessionmakers[name] = maker
        return maker

    @asynccontextmanager
    async def session(self, name: str | None = None) -> AsyncIterator[DatabaseSession]:
        """Yield an isolated session; closing rolls back uncommitted work."""
        self._ensure_open()
        resolved = self._config.default if name is None else name
        raw_session = self._sessionmaker(resolved)()
        session = DatabaseSession(raw_session, connection=resolved)
        try:
            yield session
        finally:
            await session.close()

    @asynccontextmanager
    async def transaction(self, name: str | None = None) -> AsyncIterator[DatabaseSession]:
        """Yield a session inside a transaction that commits or rolls back."""
        async with self.session(name) as session, session.transaction():
            yield session

    async def start(self) -> None:
        """Validate drivers, eagerly create engines, and optionally health-check."""
        self._ensure_open()
        if self._started:
            return
        for name in self._config.connections:
            self.engine(name)
        if self._health_check_on_startup:
            for result in await self.health_check_all():
                if not result.healthy:
                    raise DatabaseConnectionError(
                        f"Database health check failed for connection "
                        f"{result.connection!r}: {result.error or 'unknown error'}"
                    )
        self._started = True

    async def health_check(self, name: str | None = None) -> HealthCheckResult:
        """Run ``SELECT 1`` against one connection without raising on failure."""
        self._ensure_open()
        resolved = self._config.default if name is None else name
        connection = self._config.connection(resolved)
        driver = connection.driver
        try:
            async with self.engine(resolved).connect() as session:
                await session.execute(text("SELECT 1"))
        except Exception as exc:
            return HealthCheckResult(
                connection=resolved,
                driver=driver,
                healthy=False,
                error=type(exc).__name__,
            )
        return HealthCheckResult(connection=resolved, driver=driver, healthy=True)

    async def health_check_all(self) -> tuple[HealthCheckResult, ...]:
        """Run health checks for every configured connection in order."""
        return tuple([await self.health_check(name) for name in self._config.connections])

    async def close(self, name: str | None = None) -> None:
        """Dispose one engine or every engine. The operation is idempotent."""
        if self._closed:
            return
        if name is not None:
            resolved = name
            engine = self._engines.pop(resolved, None)
            self._sessionmakers.pop(resolved, None)
            if engine is not None:
                await engine.dispose()
            return

        errors: list[BaseException] = []
        for engine in reversed(list(self._engines.values())):
            try:
                await engine.dispose()
            except Exception as exc:
                errors.append(exc)
        self._engines.clear()
        self._sessionmakers.clear()
        self._closed = True
        self._started = False
        if errors:
            raise DatabaseConnectionError(
                f"Database cleanup failed with {len(errors)} error(s)"
            ) from errors[0]

    def _ensure_open(self) -> None:
        if self._closed:
            raise DatabaseError("Database manager is closed")

    def __repr__(self) -> str:
        names = ", ".join(self._config.connections)
        return (
            f"DatabaseManager(default={self._config.default!r}, "
            f"connections=[{names}], closed={self._closed})"
        )

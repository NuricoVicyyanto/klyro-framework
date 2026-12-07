from __future__ import annotations

import os
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from klyro_database import (
    Base,
    DatabaseManager,
    DatabaseSeeder,
    DatabaseSession,
    MigrationManager,
    SeederRunner,
)
from klyro_testing.exceptions import DatabaseSafetyError

__all__ = [
    "DatabaseTestHarness",
    "assert_destructive_database",
    "assert_safe_database_url",
    "create_test_database",
]


def _url_text(url: str) -> str:
    return url.strip().lower()


def assert_safe_database_url(url: str, *, destructive: bool = False) -> None:
    """Reject obviously production-looking or unsafe test database URLs."""
    value = _url_text(url)
    if not value:
        raise DatabaseSafetyError("Test database URL must be non-empty")
    if os.getenv("APP_ENV", "").lower() == "production":
        raise DatabaseSafetyError("Refusing test database operations in production")
    if "prod" in value or "production" in value:
        raise DatabaseSafetyError("Test database URL must not target production")
    if destructive and not value.startswith("sqlite") and "test" not in value:
        raise DatabaseSafetyError(
            "Destructive test database operations require a database name containing 'test'"
        )


def assert_destructive_database(url: str) -> None:
    assert_safe_database_url(url, destructive=True)


def create_test_database(
    directory: str | Path,
    *,
    name: str = "testing.sqlite3",
) -> DatabaseTestHarness:
    path = Path(directory).resolve() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    return DatabaseTestHarness(f"sqlite+aiosqlite:///{path.as_posix()}")


class DatabaseTestHarness:
    """Own a test database with explicit safety, refresh, migration, and rollback."""

    def __init__(
        self,
        url: str,
        *,
        connection: str = "default",
        manager: DatabaseManager | None = None,
    ) -> None:
        assert_safe_database_url(url)
        self.url = url
        self.connection = connection
        self.manager = manager or DatabaseManager.from_config({"url": url})
        self._started = False

    async def start(self) -> DatabaseTestHarness:
        if not self._started:
            await self.manager.start()
            self._started = True
        return self

    async def close(self) -> None:
        if self._started:
            await self.manager.close()
            self._started = False

    async def __aenter__(self) -> DatabaseTestHarness:
        return await self.start()

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> None:
        await self.close()

    async def create_all(self, models: Iterable[type[Any]] | None = None) -> None:
        metadata = Base.metadata
        selected = None if models is None else [model.__table__ for model in models]
        async with self.manager.engine(self.connection).begin() as connection:
            await connection.run_sync(
                lambda sync_connection: metadata.create_all(
                    sync_connection,
                    tables=selected,
                )
            )

    async def drop_all(self) -> None:
        assert_destructive_database(self.url)
        async with self.manager.engine(self.connection).begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)

    async def refresh(self, models: Iterable[type[Any]] | None = None) -> None:
        assert_destructive_database(self.url)
        await self.drop_all()
        await self.create_all(models)

    def migrate(self, project_root: str | Path) -> None:
        assert_destructive_database(self.url)
        MigrationManager(project_root, self.manager, connection=self.connection).migrate()

    async def seed(self, seeders: Iterable[type[DatabaseSeeder]]) -> tuple[str, ...]:
        return await SeederRunner(self.manager, connection=self.connection).run(seeders)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[DatabaseSession]:
        await self.start()
        async with self.manager.session(self.connection) as session:
            yield session

    @asynccontextmanager
    async def transaction_scope(self) -> AsyncIterator[DatabaseSession]:
        """Run work in a transaction that always rolls back on exit."""
        await self.start()
        async with self.manager.session(self.connection) as session:
            transaction = await session.raw.begin()
            try:
                yield session
            finally:
                if transaction.is_active:
                    await transaction.rollback()

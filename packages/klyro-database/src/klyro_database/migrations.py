from __future__ import annotations

import asyncio
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config as AlembicConfig
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import MetaData, make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from klyro_database.connection import DatabaseManager
from klyro_database.exceptions import MigrationError, MigrationSafetyError

__all__ = ["MigrationManager", "MigrationStatus"]

_TEMPLATE_PACKAGE = "klyro_database"


@dataclass(frozen=True, slots=True)
class MigrationStatus:
    """Database revision state relative to the migration scripts."""

    current: str | None
    head: str | None

    @property
    def is_up_to_date(self) -> bool:
        """Whether the database is at the script head."""
        return self.current == self.head


class MigrationManager:
    """Manage Alembic revisions for one project and database connection.

    Migration commands are synchronous and intended for CLI/bootstrap usage.
    Destructive operations require ``allow_destructive=True`` in addition to any
    CLI confirmation.
    """

    __slots__ = ("_connection", "_manager", "_migrations_dir", "_project_root")

    def __init__(
        self,
        project_root: str | Path,
        manager: DatabaseManager,
        *,
        connection: str | None = None,
        migrations_dir: str | Path | None = None,
    ) -> None:
        self._project_root = Path(project_root).resolve()
        self._manager = manager
        self._connection = manager.config.default if connection is None else connection
        self._migrations_dir = (
            Path(migrations_dir).resolve()
            if migrations_dir is not None
            else self._project_root / "database" / "migrations"
        )

    @property
    def project_root(self) -> Path:
        """The application project root."""
        return self._project_root

    @property
    def migrations_dir(self) -> Path:
        """The Alembic script directory."""
        return self._migrations_dir

    @property
    def connection(self) -> str:
        """The named database connection used for migrations."""
        return self._connection

    @property
    def versions_dir(self) -> Path:
        """The Alembic versions directory."""
        return self._migrations_dir / "versions"

    @property
    def is_initialized(self) -> bool:
        """Whether the migration environment exists."""
        return (self._migrations_dir / "env.py").is_file() and self.versions_dir.is_dir()

    def initialize(self) -> None:
        """Create the migration environment when it is missing."""
        if self.is_initialized:
            return
        try:
            self.versions_dir.mkdir(parents=True, exist_ok=True)
            template_root = files(_TEMPLATE_PACKAGE).joinpath("templates", "migrations")
            for name in ("env.py", "script.py.mako"):
                target = self._migrations_dir / name
                if not target.exists():
                    target.write_text(
                        template_root.joinpath(name).read_text(encoding="utf-8"),
                        encoding="utf-8",
                        newline="\n",
                    )
        except OSError as exc:
            raise MigrationError(f"Could not initialize migrations: {exc}") from exc

    def make_migration(self, message: str, *, autogenerate: bool = True) -> Path:
        """Create a new Alembic revision and return its file path."""
        if not message.strip():
            raise MigrationError("Migration message must be non-empty")
        self.initialize()
        config = self._alembic_config()
        before = self._revision_files()
        try:
            command.revision(config, message=message, autogenerate=autogenerate)
        except Exception as exc:
            raise self._error("Create migration", exc) from exc
        created = sorted(self._revision_files() - before)
        if not created:
            raise MigrationError("Alembic did not create a migration file")
        return created[-1]

    def migrate(self, revision: str = "head") -> None:
        """Upgrade the database to a revision (default head)."""
        self.initialize()
        try:
            command.upgrade(self._alembic_config(), revision)
        except Exception as exc:
            raise self._error("Migrate", exc) from exc

    def status(self) -> MigrationStatus:
        """Return the current database revision and script head."""
        self.initialize()
        config = self._alembic_config()
        try:
            head = ScriptDirectory.from_config(config).get_current_head()
            current = self._current_revision()
        except MigrationError:
            raise
        except Exception as exc:
            raise self._error("Migration status", exc) from exc
        return MigrationStatus(current=current, head=head)

    def rollback(self, *, steps: int = 1, allow_destructive: bool = False) -> None:
        """Downgrade the database by a number of revisions."""
        if not allow_destructive:
            raise MigrationSafetyError("Rollback is destructive and requires explicit approval")
        if isinstance(steps, bool) or steps < 1:
            raise MigrationError("Rollback steps must be a positive integer")
        self.initialize()
        try:
            command.downgrade(self._alembic_config(), f"-{steps}")
        except Exception as exc:
            raise self._error("Rollback", exc) from exc

    def reset(self, *, allow_destructive: bool = False) -> None:
        """Downgrade every revision back to base."""
        if not allow_destructive:
            raise MigrationSafetyError("Reset is destructive and requires explicit approval")
        self.initialize()
        try:
            command.downgrade(self._alembic_config(), "base")
        except Exception as exc:
            raise self._error("Reset migrations", exc) from exc

    def fresh(self, *, allow_destructive: bool = False) -> None:
        """Drop application tables and re-run all migrations from base."""
        if not allow_destructive:
            raise MigrationSafetyError("Fresh migration is destructive and requires approval")
        self.initialize()
        self._drop_all_tables()
        try:
            command.upgrade(self._alembic_config(), "head")
        except Exception as exc:
            raise self._error("Fresh migration", exc) from exc

    def _alembic_config(self) -> AlembicConfig:
        connection = self._manager.config.connection(self._connection)
        config = AlembicConfig()
        config.set_main_option("script_location", str(self._migrations_dir))
        config.set_main_option("sqlalchemy.url", connection.url.replace("%", "%%"))
        config.attributes["project_root"] = str(self._project_root)
        return config

    def _revision_files(self) -> set[Path]:
        if not self.versions_dir.is_dir():
            return set()
        return {path for path in self.versions_dir.glob("*.py") if path.is_file()}

    def _current_revision(self) -> str | None:
        connection = self._manager.config.connection(self._connection)

        async def current() -> str | None:
            engine = create_async_engine(connection.url, poolclass=NullPool)
            try:
                async with engine.connect() as database_connection:
                    return await database_connection.run_sync(
                        lambda sync_connection: MigrationContext.configure(
                            sync_connection
                        ).get_current_revision()
                    )
            finally:
                await engine.dispose()

        return asyncio.run(current())

    def _drop_all_tables(self) -> None:
        connection = self._manager.config.connection(self._connection)

        async def drop_all() -> None:
            engine = create_async_engine(connection.url, poolclass=NullPool)
            try:
                async with engine.begin() as database_connection:

                    def drop(sync_connection: Any) -> None:
                        metadata = MetaData()
                        metadata.reflect(bind=sync_connection)
                        metadata.drop_all(bind=sync_connection)

                    await database_connection.run_sync(drop)
            finally:
                await engine.dispose()

        try:
            asyncio.run(drop_all())
        except Exception as exc:
            raise self._error("Drop all tables", exc) from exc

    def _error(self, operation: str, exc: BaseException) -> MigrationError:
        connection = self._manager.config.connection(self._connection)
        message = str(exc)
        try:
            password = make_url(connection.url).password
        except Exception:
            password = None
        if password:
            message = message.replace(password, "**********")
        return MigrationError(f"{operation} failed ({type(exc).__name__}): {message}")

    def __repr__(self) -> str:
        return (
            f"MigrationManager(project_root={str(self._project_root)!r}, "
            f"connection={self._connection!r}, initialized={self.is_initialized})"
        )

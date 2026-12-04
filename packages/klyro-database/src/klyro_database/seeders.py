from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Iterable
from types import ModuleType
from typing import Any

from klyro_database.connection import DatabaseManager
from klyro_database.exceptions import SeederError
from klyro_database.session import DatabaseSession

__all__ = ["DatabaseSeeder", "SeederRunner", "discover_seeders"]


class DatabaseSeeder:
    """Base class for seeders that receive an explicit database session."""

    __slots__ = ("session",)

    def __init__(self, session: DatabaseSession) -> None:
        self.session = session

    async def run(self) -> None:
        """Execute this seeder. Subclasses must override this method."""
        raise NotImplementedError("DatabaseSeeder subclasses must implement run()")

    async def call(self, seeder: type[DatabaseSeeder]) -> None:
        """Run another seeder with the same session and transaction."""
        if not issubclass(seeder, DatabaseSeeder):
            raise SeederError("call() requires a DatabaseSeeder subclass")
        await seeder(self.session).run()


class SeederRunner:
    """Execute seeders inside one transaction on a named connection."""

    __slots__ = ("_connection", "_manager")

    def __init__(self, manager: DatabaseManager, *, connection: str | None = None) -> None:
        self._manager = manager
        self._connection = connection

    async def run(
        self,
        seeders: Iterable[type[DatabaseSeeder]],
    ) -> tuple[str, ...]:
        """Run seeders in order and return their qualified names."""
        selected = list(seeders)
        for seeder in selected:
            if not isinstance(seeder, type) or not issubclass(seeder, DatabaseSeeder):
                raise SeederError("Seeders must be DatabaseSeeder subclasses")
        names: list[str] = []
        try:
            async with self._manager.transaction(self._connection) as session:
                for seeder in selected:
                    await seeder(session).run()
                    names.append(f"{seeder.__module__}.{seeder.__qualname__}")
        except SeederError:
            raise
        except Exception as exc:
            raise SeederError(f"Seeder execution failed: {type(exc).__name__}") from exc
        return tuple(names)

    async def run_package(self, package: str) -> tuple[str, ...]:
        """Discover and run seeders from a package."""
        return await self.run(discover_seeders(package))


def _module_seeders(module: ModuleType) -> list[type[DatabaseSeeder]]:
    found: list[type[DatabaseSeeder]] = []
    for _, value in sorted(vars(module).items()):
        if (
            isinstance(value, type)
            and value is not DatabaseSeeder
            and issubclass(value, DatabaseSeeder)
            and value.__module__ == module.__name__
        ):
            found.append(value)
    return found


def discover_seeders(package: str | ModuleType) -> tuple[type[DatabaseSeeder], ...]:
    """Discover seeder classes defined in a package's modules deterministically."""
    try:
        module = importlib.import_module(package) if isinstance(package, str) else package
        if not hasattr(module, "__path__"):
            raise SeederError(f"Seeder discovery target is not a package: {module.__name__}")
        discovered: dict[type[DatabaseSeeder], Any] = {}
        for info in sorted(
            pkgutil.iter_modules(module.__path__, prefix=f"{module.__name__}."),
            key=lambda item: item.name,
        ):
            if info.name.rsplit(".", 1)[-1].startswith("_"):
                continue
            seeder_module = importlib.import_module(info.name)
            for seeder in _module_seeders(seeder_module):
                discovered.setdefault(seeder, None)
    except SeederError:
        raise
    except Exception as exc:
        raise SeederError(f"Seeder discovery failed: {type(exc).__name__}: {exc}") from exc

    return tuple(
        sorted(
            discovered,
            key=lambda seeder: f"{seeder.__module__}.{seeder.__qualname__}",
        )
    )

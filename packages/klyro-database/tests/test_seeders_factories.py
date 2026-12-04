from __future__ import annotations

import sys
from pathlib import Path

import pytest
from db_models import Author, FactoryUser

from klyro_database import (
    DatabaseManager,
    DatabaseSeeder,
    Factory,
    FactoryError,
    SeederError,
    SeederRunner,
    discover_seeders,
)


class AuthorSeeder(DatabaseSeeder):
    async def run(self) -> None:
        await self.session.query(Author).create(
            name="Seeded",
            email="seeded@example.test",
        )


class FailingSeeder(DatabaseSeeder):
    async def run(self) -> None:
        await self.session.query(Author).create(
            name="Failing",
            email="failing@example.test",
        )
        raise RuntimeError("seeder failure")


class AuthorFactory(Factory[Author]):
    model = Author

    def definition(self, sequence: int) -> dict[str, object]:
        return {
            "name": f"User {sequence}",
            "email": f"user{sequence}@example.test",
            "nickname": self.random.choice([None, "nick"]),
        }


async def test_seeder_execution_and_rollback(manager: DatabaseManager) -> None:
    runner = SeederRunner(manager)
    names = await runner.run([AuthorSeeder])

    assert names == (f"{AuthorSeeder.__module__}.AuthorSeeder",)
    async with manager.session() as session:
        assert [author.name for author in await session.query(Author).get()] == ["Seeded"]

    with pytest.raises(SeederError, match="failed"):
        await runner.run([FailingSeeder])

    async with manager.session() as session:
        assert await session.query(Author).count() == 1


async def test_base_seeder_requires_run_implementation(manager: DatabaseManager) -> None:
    async with manager.session() as session:
        with pytest.raises(NotImplementedError, match="implement run"):
            await DatabaseSeeder(session).run()


def test_seeder_discovery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    package = tmp_path / "discoverable_seeders"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "alpha.py").write_text(
        "from klyro_database import DatabaseSeeder\n\n"
        "class AlphaSeeder(DatabaseSeeder):\n"
        "    async def run(self):\n"
        "        pass\n",
        encoding="utf-8",
    )
    (package / "beta.py").write_text(
        "from klyro_database import DatabaseSeeder\n\n"
        "class BetaSeeder(DatabaseSeeder):\n"
        "    async def run(self):\n"
        "        pass\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        discovered = discover_seeders("discoverable_seeders")
    finally:
        for name in list(sys.modules):
            if name == "discoverable_seeders" or name.startswith("discoverable_seeders."):
                del sys.modules[name]

    assert [seeder.__name__ for seeder in discovered] == ["AlphaSeeder", "BetaSeeder"]


async def test_factory_is_deterministic_and_creates_models(manager: DatabaseManager) -> None:
    first = AuthorFactory(seed=42).times(3)
    second = AuthorFactory(seed=42).times(3)

    first_values = [user.to_dict() for user in first.make()]
    second_values = [user.to_dict() for user in second.make()]

    assert first_values == second_values
    assert [value["name"] for value in first_values] == [
        "User 0",
        "User 1",
        "User 2",
    ]

    async with manager.transaction() as session:
        created = await AuthorFactory(seed=1).times(2).state(nickname="factory").create(session)
        assert [user.nickname for user in created] == ["factory", "factory"]

    async with manager.session() as session:
        assert await session.query(Author).count() == 2


def test_factory_validation() -> None:
    class InvalidFactory(Factory[FactoryUser]):
        def definition(self, sequence: int) -> dict[str, object]:
            return {"name": f"User {sequence}", "email": f"user{sequence}@example.test"}

    with pytest.raises(FactoryError, match="model"):
        InvalidFactory().make()
    with pytest.raises(FactoryError, match="at least 1"):
        AuthorFactory().times(0)
    with pytest.raises(NotImplementedError, match="definition"):

        class UndefinedFactory(Factory[FactoryUser]):
            model = FactoryUser

        UndefinedFactory().make()


async def test_factory_create_uses_supplied_session(manager: DatabaseManager) -> None:
    async with manager.transaction() as session:
        users = await AuthorFactory(seed=7).times(2).create(session)
    assert [user.name for user in users] == ["User 0", "User 1"]

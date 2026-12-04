from __future__ import annotations

import asyncio

import pytest
from db_models import Author

from klyro_database import DatabaseError, DatabaseManager, TransactionError


async def test_manager_transaction_commits_and_rolls_back(manager: DatabaseManager) -> None:
    async with manager.transaction() as session:
        await session.query(Author).create(name="Committed", email="committed@example.test")

    with pytest.raises(RuntimeError, match="rollback"):
        async with manager.transaction() as session:
            await session.query(Author).create(name="Rolled", email="rolled@example.test")
            raise RuntimeError("rollback")

    async with manager.session() as session:
        assert [author.name for author in await session.query(Author).get()] == ["Committed"]


async def test_uncommitted_session_work_is_rolled_back_on_close(
    manager: DatabaseManager,
) -> None:
    async with manager.session() as session:
        await session.query(Author).create(name="Transient", email="transient@example.test")

    async with manager.session() as session:
        assert await session.query(Author).count() == 0


async def test_manual_commit_and_rollback(manager: DatabaseManager) -> None:
    async with manager.session() as session:
        await session.begin()
        await session.query(Author).create(name="Manual", email="manual@example.test")
        await session.commit()

    async with manager.session() as session:
        await session.begin()
        await session.query(Author).create(name="Manual2", email="manual2@example.test")
        await session.rollback()

    async with manager.session() as session:
        assert [author.name for author in await session.query(Author).get()] == ["Manual"]


async def test_nested_transactions_use_savepoints(manager: DatabaseManager) -> None:
    async with manager.session() as session, session.transaction():
        await session.query(Author).create(name="Outer", email="outer@example.test")
        with pytest.raises(RuntimeError, match="nested"):
            async with session.transaction(nested=True):
                await session.query(Author).create(name="Nested", email="nested@example.test")
                raise RuntimeError("nested")
        await session.query(Author).create(name="After", email="after@example.test")

    async with manager.session() as session:
        assert {author.name for author in await session.query(Author).get()} == {
            "Outer",
            "After",
        }


async def test_invalid_transaction_states_are_explicit(manager: DatabaseManager) -> None:
    async with manager.session() as session:
        await session.begin()
        with pytest.raises(TransactionError, match="already active"):
            await session.begin()
        with pytest.raises(TransactionError, match="already active"):
            async with session.transaction():
                pass
        await session.rollback()

        with pytest.raises(TransactionError, match="require an active"):
            async with session.transaction(nested=True):
                pass


async def test_closed_session_and_closed_manager_errors(manager: DatabaseManager) -> None:
    async with manager.session() as session:
        await session.execute(Author.__table__.select())

    with pytest.raises(TransactionError, match="closed"):
        await session.execute(Author.__table__.select())

    await manager.close()
    with pytest.raises(DatabaseError, match="closed"):
        manager.engine()


async def test_concurrent_sessions_are_isolated(manager: DatabaseManager) -> None:
    async def create(index: int) -> None:
        async with manager.transaction() as session:
            await session.query(Author).create(
                name=f"Concurrent {index}",
                email=f"concurrent{index}@example.test",
            )

    await asyncio.gather(*(create(index) for index in range(5)))

    async with manager.session() as session:
        assert await session.query(Author).count() == 5

from __future__ import annotations

import importlib.util
import os

import pytest
from db_models import OptionalDriverRecord

from klyro_database import DatabaseManager


async def _exercise(url: str, driver_module: str) -> None:
    if importlib.util.find_spec(driver_module) is None:
        pytest.fail(
            f"{driver_module} is not installed; install klyro-database extras before "
            "running optional driver tests"
        )
    database = DatabaseManager.from_config({"url": url})
    await database.start()
    try:
        health = await database.health_check()
        assert health.healthy is True, health.error
        async with database.engine().begin() as connection:
            await connection.run_sync(
                lambda sync_connection: OptionalDriverRecord.__table__.create(
                    sync_connection, checkfirst=True
                )
            )
        try:
            async with database.transaction() as session:
                record = await session.query(OptionalDriverRecord).create(name="optional")
            async with database.session() as session:
                found = await session.query(OptionalDriverRecord).find(record.id)
                assert found is not None
                assert found.name == "optional"
                assert await session.query(OptionalDriverRecord).count() == 1
        finally:
            async with database.engine().begin() as connection:
                await connection.run_sync(
                    lambda sync_connection: OptionalDriverRecord.__table__.drop(
                        sync_connection, checkfirst=True
                    )
                )
    finally:
        await database.close()


@pytest.mark.skipif(
    not os.getenv("KLYRO_TEST_POSTGRES_URL"),
    reason="KLYRO_TEST_POSTGRES_URL is not configured",
)
async def test_postgresql_integration() -> None:
    await _exercise(os.environ["KLYRO_TEST_POSTGRES_URL"], "asyncpg")


@pytest.mark.skipif(
    not os.getenv("KLYRO_TEST_MYSQL_URL"),
    reason="KLYRO_TEST_MYSQL_URL is not configured",
)
async def test_mysql_integration() -> None:
    await _exercise(os.environ["KLYRO_TEST_MYSQL_URL"], "aiomysql")

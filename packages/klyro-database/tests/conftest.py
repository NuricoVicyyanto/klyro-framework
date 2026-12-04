from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from db_models import Base

from klyro_database import DatabaseManager


@pytest.fixture
async def manager(tmp_path: Path) -> AsyncIterator[DatabaseManager]:
    database = DatabaseManager.from_config(
        {
            "url": f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
            "pool_size": 5,
            "max_overflow": 2,
        }
    )
    await database.start()
    async with database.engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    try:
        yield database
    finally:
        await database.close()

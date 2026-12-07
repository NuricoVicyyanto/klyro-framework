from __future__ import annotations

from pathlib import Path

import pytest

from klyro_database import Mapped, Model, String, mapped_column
from klyro_testing import (
    DatabaseSafetyError,
    assert_destructive_database,
    assert_safe_database_url,
    create_test_database,
)


class WidgetRecord(Model):
    __tablename__ = "testing_widgets"

    name: Mapped[str] = mapped_column(String(120), nullable=False)


async def test_database_harness_refresh_and_transaction_rollback(tmp_path: Path) -> None:
    database = create_test_database(tmp_path)
    await database.start()
    try:
        await database.create_all(models=[WidgetRecord])
        async with database.transaction_scope() as session:
            await session.query(WidgetRecord).create(name="rolled back")
        async with database.session() as session:
            assert await session.query(WidgetRecord).count() == 0

        async with database.session() as session:
            await session.query(WidgetRecord).create(name="kept")
            await session.commit()
        async with database.session() as session:
            assert await session.query(WidgetRecord).count() == 1

        await database.refresh(models=[WidgetRecord])
        async with database.session() as session:
            assert await session.query(WidgetRecord).count() == 0
    finally:
        await database.close()


async def test_database_safety_checks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert_safe_database_url("sqlite+aiosqlite:///./test.db")
    assert_destructive_database("postgresql+asyncpg://user:pass@localhost/test_db")
    with pytest.raises(DatabaseSafetyError, match="production"):
        assert_destructive_database("postgresql+asyncpg://user:pass@localhost/prod")
    with pytest.raises(DatabaseSafetyError, match="production"):
        assert_safe_database_url("postgresql+asyncpg://user:pass@localhost/production")
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(DatabaseSafetyError, match="production"):
        assert_safe_database_url("sqlite+aiosqlite:///./test.db")
    with pytest.raises(DatabaseSafetyError, match="non-empty"):
        assert_safe_database_url("")

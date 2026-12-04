from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import text

from klyro import Config
from klyro_database import (
    DatabaseConfig,
    DatabaseConfigurationError,
    DatabaseDriver,
    DatabaseError,
    DatabaseManager,
    DriverError,
    PoolExhaustedError,
)
from klyro_database.drivers import (
    build_connect_args,
    is_memory_sqlite,
    normalize_database_url,
    redacted_url,
    validate_driver_available,
)


def test_flat_database_configuration_is_backward_compatible() -> None:
    config = DatabaseConfig.from_mapping(
        {
            "url": "sqlite:///database/legacy.db",
            "echo": "false",
            "pool_size": "3",
            "query_timeout": "5",
        }
    )

    assert config.default == "default"
    connection = config.default_connection
    assert connection.url == "sqlite+aiosqlite:///database/legacy.db"
    assert connection.driver is DatabaseDriver.SQLITE
    assert connection.echo is False
    assert connection.pool_size == 3
    assert connection.query_timeout == 5.0


def test_named_connections_and_default_validation() -> None:
    config = DatabaseConfig.from_mapping(
        {
            "default": "primary",
            "connections": {
                "primary": {"url": "sqlite+aiosqlite:///primary.db"},
                "analytics": {"url": "sqlite+aiosqlite:///analytics.db"},
            },
        }
    )

    assert config.default == "primary"
    assert set(config.connections) == {"primary", "analytics"}
    assert config.connection("analytics").driver is DatabaseDriver.SQLITE
    with pytest.raises(DatabaseConfigurationError, match="Unknown"):
        config.connection("missing")


def test_configuration_validation_errors_are_explicit() -> None:
    with pytest.raises(DatabaseConfigurationError, match="requires"):
        DatabaseConfig.from_mapping({})
    with pytest.raises(DatabaseConfigurationError, match="at least one"):
        DatabaseConfig.from_mapping({"connections": {}})
    with pytest.raises(DatabaseConfigurationError, match="not defined"):
        DatabaseConfig.from_mapping(
            {
                "default": "missing",
                "connections": {"default": {"url": "sqlite+aiosqlite:///a.db"}},
            }
        )
    with pytest.raises(DatabaseConfigurationError, match="Invalid"):
        DatabaseConfig.from_mapping(
            {"connections": {"default": {"url": "sqlite+aiosqlite:///a.db", "pool_size": 0}}}
        )


def test_configuration_can_load_from_application_namespace() -> None:
    config = Config(
        {
            "database": {
                "url": "sqlite+aiosqlite:///app.db",
            }
        }
    )

    result = DatabaseConfig.from_config(config)

    assert result.default_connection.url == "sqlite+aiosqlite:///app.db"
    with pytest.raises(DatabaseConfigurationError, match="namespace"):
        DatabaseConfig.from_config(Config({"app": {}}))


def test_url_normalization_and_redaction() -> None:
    assert (
        normalize_database_url("postgresql://user:secret@localhost/app")
        == "postgresql+asyncpg://user:secret@localhost/app"
    )
    assert (
        normalize_database_url("mysql://user:secret@localhost/app")
        == "mysql+aiomysql://user:secret@localhost/app"
    )
    assert normalize_database_url("sqlite:///relative.db") == "sqlite+aiosqlite:///relative.db"
    assert "secret" not in redacted_url("postgresql://user:secret@localhost/app")
    assert "not-a-driver" not in redacted_url("not-a-driver://user:secret@host/db")


def test_unsupported_and_invalid_urls_raise_driver_errors() -> None:
    with pytest.raises(DriverError, match="Unsupported"):
        normalize_database_url("postgresql+psycopg://localhost/app")
    with pytest.raises(DriverError, match="non-empty"):
        normalize_database_url("")
    with pytest.raises(DriverError, match="scheme"):
        normalize_database_url("localhost/app")


def test_optional_driver_validation_is_explicit() -> None:
    if importlib.util.find_spec("asyncpg") is None:
        with pytest.raises(DriverError, match=r"asyncpg.*postgres"):
            validate_driver_available("postgresql+asyncpg://localhost/app")
    if importlib.util.find_spec("aiomysql") is None:
        with pytest.raises(DriverError, match=r"aiomysql.*mysql"):
            validate_driver_available("mysql+aiomysql://localhost/app")

    assert validate_driver_available("sqlite+aiosqlite:///test.db") is DatabaseDriver.SQLITE


def test_driver_connect_arguments_and_memory_detection() -> None:
    assert build_connect_args(
        "sqlite+aiosqlite:///:memory:",
        query_timeout=7,
        connect_args={"timeout": 1},
    ) == {"timeout": 1}
    assert is_memory_sqlite("sqlite+aiosqlite:///:memory:") is True
    assert is_memory_sqlite("sqlite+aiosqlite:///file.db") is False
    assert (
        build_connect_args(
            "postgresql+asyncpg://localhost/app",
            query_timeout=12,
        )["command_timeout"]
        == 12
    )
    assert (
        build_connect_args(
            "mysql+aiomysql://localhost/app",
            query_timeout=9,
        )
        == {}
    )
    assert (
        build_connect_args(
            "mysql+aiomysql://localhost/app",
            query_timeout=9,
            connect_args={"read_timeout": 3},
        )["read_timeout"]
        == 3
    )


async def test_multiple_connections_and_health_checks(tmp_path: Path) -> None:
    database = DatabaseManager.from_config(
        {
            "default": "first",
            "connections": {
                "first": {"url": f"sqlite+aiosqlite:///{tmp_path / 'first.db'}"},
                "second": {"url": f"sqlite+aiosqlite:///{tmp_path / 'second.db'}"},
            },
        }
    )
    await database.start()
    try:
        results = await database.health_check_all()
        assert [result.healthy for result in results] == [True, True]
        assert [result.connection for result in results] == ["first", "second"]
        assert database.connection_names == ("first", "second")
        assert database.connection("second").safe_url.endswith("second.db")
    finally:
        await database.close()

    assert database.is_closed is True
    await database.close()
    with pytest.raises(DatabaseError, match="closed"):
        database.engine("first")


async def test_engine_pool_options_and_memory_pool(tmp_path: Path) -> None:
    database = DatabaseManager.from_config(
        {
            "connections": {
                "default": {
                    "url": f"sqlite+aiosqlite:///{tmp_path / 'pool.db'}",
                    "pool_size": 3,
                    "max_overflow": 4,
                }
            }
        }
    )
    try:
        engine = database.engine()
        assert engine.pool.size() == 3
        memory = DatabaseManager.from_config({"url": "sqlite+aiosqlite:///:memory:"})
        try:
            assert memory.engine().pool.__class__.__name__ == "StaticPool"
        finally:
            await memory.close()
    finally:
        await database.close()


async def test_application_database_provider_lifecycle(tmp_path: Path) -> None:
    from klyro import Application
    from klyro_database import DatabaseServiceProvider

    app = Application(
        config={
            "app": {"env": "testing"},
            "database": {
                "url": f"sqlite+aiosqlite:///{tmp_path / 'app.db'}",
            },
        }
    )
    app.register_provider(DatabaseServiceProvider)

    await app.start()
    manager = app.container.resolve(DatabaseManager)
    async with manager.session() as session:
        await session.execute(text("SELECT 1"))

    await app.shutdown()

    assert manager.is_closed is True
    assert app.container.is_closed is True


async def test_pool_exhaustion_is_reported(tmp_path: Path) -> None:
    database = DatabaseManager.from_config(
        {
            "url": f"sqlite+aiosqlite:///{tmp_path / 'pool-timeout.db'}",
            "pool_size": 1,
            "max_overflow": 0,
            "pool_timeout": "0.05",
        }
    )
    try:
        async with database.session() as held:
            await held.execute(text("SELECT 1"))
            with pytest.raises(PoolExhaustedError):
                async with database.session() as blocked:
                    await blocked.execute(text("SELECT 1"))
    finally:
        await database.close()


async def test_request_handlers_receive_manager_and_use_isolated_sessions(
    tmp_path: Path,
) -> None:
    import json

    from klyro import Application, Request
    from klyro_database import DatabaseServiceProvider

    app = Application(
        config={"database": {"url": f"sqlite+aiosqlite:///{tmp_path / 'requests.db'}"}}
    )
    app.register_provider(DatabaseServiceProvider)

    @app.get("/database")
    async def database_handler(manager: DatabaseManager) -> dict[str, int]:
        async with manager.session() as session:
            value = await session.scalar(text("SELECT 1"))
        return {"value": int(value)}

    await app.start()
    try:
        first = await app.handle_request(Request(method="GET", path="/database"))
        second = await app.handle_request(Request(method="GET", path="/database"))
    finally:
        await app.shutdown()

    assert first.status_code == 200
    assert json.loads(first.body) == {"value": 1}
    assert first is not second


def test_connection_reprs_never_expose_passwords() -> None:
    config = DatabaseConfig.from_mapping({"url": "postgresql://app:super-secret@localhost/app"})
    connection = config.default_connection
    database = DatabaseManager(config)

    assert "super-secret" not in repr(connection)
    assert "super-secret" not in repr(config)
    assert "super-secret" not in repr(database)
    assert connection.safe_url == "postgresql+asyncpg://app:***@localhost/app"

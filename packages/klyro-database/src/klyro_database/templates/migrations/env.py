from __future__ import annotations

import asyncio
import importlib
import pkgutil
import sys
from logging.config import fileConfig

from alembic import context
from klyro_database import Model
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

project_root = config.attributes.get("project_root")
if project_root and project_root not in sys.path:
    sys.path.insert(0, project_root)

try:
    import app.models as models_package
except ModuleNotFoundError as exc:
    if exc.name != "app.models":
        raise
else:
    for module_info in pkgutil.walk_packages(
        models_package.__path__, models_package.__name__ + "."
    ):
        importlib.import_module(module_info.name)

target_metadata = Model.metadata


def run_migrations_offline() -> None:
    """Run migrations in offline SQL-generation mode."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: object) -> None:
    """Configure Alembic against an active synchronous connection proxy."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        render_as_batch=getattr(getattr(connection, "dialect", None), "name", "") == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Create the async engine and run migrations through ``run_sync``."""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    try:
        async with connectable.connect() as connection:
            await connection.run_sync(do_run_migrations)
    finally:
        await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in online mode."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

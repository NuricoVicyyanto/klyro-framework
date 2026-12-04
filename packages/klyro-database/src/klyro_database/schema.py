from __future__ import annotations

import re
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from typing import Any

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import Column, MetaData, Table
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.ext.asyncio import AsyncConnection

from klyro_database.connection import DatabaseManager
from klyro_database.exceptions import SchemaError

__all__ = ["SchemaBuilder", "TableAlteration"]

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _validate_identifier(value: str, *, kind: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise SchemaError(
            f"Invalid {kind} name {value!r}; use unqualified letters, digits, and underscores"
        )
    return value


class TableAlteration:
    """Alterations executed on one table and one database transaction."""

    __slots__ = ("_connection", "_dialect", "_table")

    def __init__(self, connection: AsyncConnection, table: str) -> None:
        self._connection = connection
        self._table = _validate_identifier(table, kind="table")
        self._dialect = connection.dialect.name

    async def add_column(self, column: Column[Any]) -> None:
        """Add a column, using Alembic batch mode on SQLite."""
        if not isinstance(column, Column):
            raise SchemaError("add_column requires a SQLAlchemy Column")
        _validate_identifier(column.name, kind="column")

        def apply(sync_connection: Any) -> None:
            operations = Operations(MigrationContext.configure(sync_connection))
            if self._dialect == "sqlite":
                with operations.batch_alter_table(self._table) as batch:
                    batch.add_column(column)
            else:
                operations.add_column(self._table, column)

        await self._connection.run_sync(apply)

    async def drop_column(self, name: str) -> None:
        """Drop a column, using Alembic batch mode on SQLite."""
        _validate_identifier(name, kind="column")

        def apply(sync_connection: Any) -> None:
            operations = Operations(MigrationContext.configure(sync_connection))
            if self._dialect == "sqlite":
                with operations.batch_alter_table(self._table) as batch:
                    batch.drop_column(name)
            else:
                operations.drop_column(self._table, name)

        await self._connection.run_sync(apply)

    async def create_index(
        self,
        name: str,
        columns: Iterable[str],
        *,
        unique: bool = False,
    ) -> None:
        """Create an index on one or more columns."""
        index_name = _validate_identifier(name, kind="index")
        resolved = [_validate_identifier(column, kind="column") for column in columns]
        if not resolved:
            raise SchemaError("create_index requires at least one column")

        def apply(sync_connection: Any) -> None:
            operations = Operations(MigrationContext.configure(sync_connection))
            operations.create_index(index_name, self._table, resolved, unique=unique)

        await self._connection.run_sync(apply)

    async def drop_index(self, name: str) -> None:
        """Drop an index by name."""
        index_name = _validate_identifier(name, kind="index")

        def apply(sync_connection: Any) -> None:
            operations = Operations(MigrationContext.configure(sync_connection))
            operations.drop_index(index_name, table_name=self._table)

        await self._connection.run_sync(apply)

    async def add_foreign_key(
        self,
        name: str,
        columns: Iterable[str],
        *,
        referent_table: str,
        referent_columns: Iterable[str],
        ondelete: str | None = None,
    ) -> None:
        """Add a foreign key constraint."""
        constraint = _validate_identifier(name, kind="foreign key")
        local_columns = [_validate_identifier(column, kind="column") for column in columns]
        remote_table = _validate_identifier(referent_table, kind="table")
        remote_columns = [
            _validate_identifier(column, kind="column") for column in referent_columns
        ]
        if not local_columns or not remote_columns:
            raise SchemaError("Foreign keys require local and referent columns")

        def apply(sync_connection: Any) -> None:
            operations = Operations(MigrationContext.configure(sync_connection))
            if self._dialect == "sqlite":
                with operations.batch_alter_table(self._table) as batch:
                    batch.create_foreign_key(
                        constraint,
                        remote_table,
                        local_columns,
                        remote_columns,
                        ondelete=ondelete,
                    )
            else:
                operations.create_foreign_key(
                    constraint,
                    self._table,
                    remote_table,
                    local_columns,
                    remote_columns,
                    ondelete=ondelete,
                )

        await self._connection.run_sync(apply)

    async def add_unique_constraint(self, name: str, columns: Iterable[str]) -> None:
        """Add a unique constraint."""
        constraint = _validate_identifier(name, kind="unique constraint")
        resolved = [_validate_identifier(column, kind="column") for column in columns]
        if not resolved:
            raise SchemaError("Unique constraints require at least one column")

        def apply(sync_connection: Any) -> None:
            operations = Operations(MigrationContext.configure(sync_connection))
            if self._dialect == "sqlite":
                with operations.batch_alter_table(self._table) as batch:
                    batch.create_unique_constraint(constraint, resolved)
            else:
                operations.create_unique_constraint(constraint, self._table, resolved)

        await self._connection.run_sync(apply)


class SchemaBuilder:
    """Async schema API translated through SQLAlchemy and Alembic."""

    __slots__ = ("_connection", "_manager")

    def __init__(self, manager: DatabaseManager, *, connection: str | None = None) -> None:
        self._manager = manager
        self._connection = manager.config.default if connection is None else connection

    async def create_table(
        self,
        name: str,
        *columns: Column[Any],
        if_not_exists: bool = False,
    ) -> None:
        """Create a table from SQLAlchemy column definitions."""
        table_name = _validate_identifier(name, kind="table")
        if not columns:
            raise SchemaError("create_table requires at least one column")
        for column in columns:
            if not isinstance(column, Column):
                raise SchemaError("create_table accepts SQLAlchemy Column objects")
        metadata = MetaData()
        table = Table(table_name, metadata, *columns)

        def apply(sync_connection: Any) -> None:
            table.create(sync_connection, checkfirst=if_not_exists)

        try:
            async with self._manager.engine(self._connection).begin() as connection:
                await connection.run_sync(apply)
        except SchemaError:
            raise
        except Exception as exc:
            raise SchemaError(f"Could not create table {table_name!r}") from exc

    async def drop_table(self, name: str, *, if_exists: bool = False) -> None:
        """Drop a table by name."""
        table_name = _validate_identifier(name, kind="table")

        def apply(sync_connection: Any) -> None:
            if if_exists and table_name not in sa_inspect(sync_connection).get_table_names():
                return
            metadata = MetaData()
            table = Table(table_name, metadata, autoload_with=sync_connection)
            table.drop(sync_connection, checkfirst=if_exists)

        try:
            async with self._manager.engine(self._connection).begin() as connection:
                await connection.run_sync(apply)
        except Exception as exc:
            raise SchemaError(f"Could not drop table {table_name!r}") from exc

    @asynccontextmanager
    async def alter_table(self, name: str) -> AsyncIterator[TableAlteration]:
        """Open a table alteration context."""
        table_name = _validate_identifier(name, kind="table")
        try:
            async with self._manager.engine(self._connection).begin() as connection:
                yield TableAlteration(connection, table_name)
        except SchemaError:
            raise
        except Exception as exc:
            raise SchemaError(f"Could not alter table {table_name!r}") from exc

    async def add_column(self, table: str, column: Column[Any]) -> None:
        """Add one column through an alteration context."""
        async with self.alter_table(table) as alteration:
            await alteration.add_column(column)

    async def drop_column(self, table: str, column: str) -> None:
        """Drop one column through an alteration context."""
        async with self.alter_table(table) as alteration:
            await alteration.drop_column(column)

    async def create_index(
        self,
        name: str,
        table: str,
        columns: Iterable[str],
        *,
        unique: bool = False,
    ) -> None:
        """Create an index through an alteration context."""
        async with self.alter_table(table) as alteration:
            await alteration.create_index(name, columns, unique=unique)

    async def drop_index(self, name: str, table: str) -> None:
        """Drop an index through an alteration context."""
        async with self.alter_table(table) as alteration:
            await alteration.drop_index(name)

    async def add_foreign_key(
        self,
        name: str,
        table: str,
        columns: Iterable[str],
        *,
        referent_table: str,
        referent_columns: Iterable[str],
        ondelete: str | None = None,
    ) -> None:
        """Add a foreign key through an alteration context."""
        async with self.alter_table(table) as alteration:
            await alteration.add_foreign_key(
                name,
                columns,
                referent_table=referent_table,
                referent_columns=referent_columns,
                ondelete=ondelete,
            )

    async def add_unique_constraint(
        self,
        name: str,
        table: str,
        columns: Iterable[str],
    ) -> None:
        """Add a unique constraint through an alteration context."""
        async with self.alter_table(table) as alteration:
            await alteration.add_unique_constraint(name, columns)

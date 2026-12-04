from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any, TypeVar

from sqlalchemy import Executable
from sqlalchemy.engine import Result, ScalarResult
from sqlalchemy.exc import TimeoutError as SATimeoutError
from sqlalchemy.ext.asyncio import AsyncSession

from klyro_database.exceptions import PoolExhaustedError, TransactionError

if TYPE_CHECKING:
    from klyro_database.model import Model
    from klyro_database.query import QueryBuilder

__all__ = ["DatabaseSession"]

ModelT = TypeVar("ModelT", bound="Model")


class DatabaseSession:
    """A wrapper around one ``AsyncSession`` with explicit transaction control.

    Sessions are created by :class:`DatabaseManager` and must not be shared
    across concurrent requests or tasks. Closing a session rolls back any
    uncommitted transaction.
    """

    __slots__ = ("_closed", "_connection", "_session")

    def __init__(self, session: AsyncSession, *, connection: str = "default") -> None:
        self._session = session
        self._connection = connection
        self._closed = False

    @property
    def raw(self) -> AsyncSession:
        """The underlying SQLAlchemy async session for advanced use cases."""
        return self._session

    @property
    def connection(self) -> str:
        """The named connection this session belongs to."""
        return self._connection

    @property
    def in_transaction(self) -> bool:
        """Whether the underlying session currently has an active transaction."""
        return self._session.in_transaction()

    async def execute(self, statement: Executable) -> Result[Any]:
        """Execute a SQLAlchemy statement."""
        self._ensure_open()
        try:
            return await self._session.execute(statement)
        except SATimeoutError as exc:
            raise PoolExhaustedError("Timed out waiting for a database connection") from exc

    async def scalar(self, statement: Executable) -> Any:
        """Execute a statement and return its first scalar value."""
        self._ensure_open()
        try:
            return await self._session.scalar(statement)
        except SATimeoutError as exc:
            raise PoolExhaustedError("Timed out waiting for a database connection") from exc

    async def scalars(self, statement: Executable) -> ScalarResult[Any]:
        """Execute a statement and return a scalar result."""
        self._ensure_open()
        try:
            return await self._session.scalars(statement)
        except SATimeoutError as exc:
            raise PoolExhaustedError("Timed out waiting for a database connection") from exc

    def add(self, instance: object) -> None:
        """Add an object to the session."""
        self._ensure_open()
        self._session.add(instance)

    async def delete(self, instance: object) -> None:
        """Mark an object for deletion."""
        self._ensure_open()
        await self._session.delete(instance)

    async def flush(self) -> None:
        """Flush pending changes without committing."""
        self._ensure_open()
        await self._session.flush()

    async def refresh(self, instance: object) -> None:
        """Refresh an object from the database."""
        self._ensure_open()
        await self._session.refresh(instance)

    async def begin(self) -> None:
        """Begin a transaction explicitly."""
        self._ensure_open()
        if self.in_transaction:
            raise TransactionError(
                "A transaction is already active; use transaction(nested=True) for a savepoint"
            )
        await self._session.begin()

    async def commit(self) -> None:
        """Commit the active transaction."""
        self._ensure_open()
        await self._session.commit()

    async def rollback(self) -> None:
        """Roll back the active transaction."""
        self._ensure_open()
        await self._session.rollback()

    @asynccontextmanager
    async def transaction(self, *, nested: bool = False) -> AsyncIterator[DatabaseSession]:
        """Run a transaction context, committing on success and rolling back on failure."""
        self._ensure_open()
        if nested:
            if not self.in_transaction:
                raise TransactionError("Nested transactions require an active transaction")
            transaction = await self._session.begin_nested()
        else:
            if self.in_transaction:
                raise TransactionError(
                    "A transaction is already active; use transaction(nested=True) for a savepoint"
                )
            transaction = await self._session.begin()
        try:
            yield self
        except BaseException:
            await transaction.rollback()
            raise
        else:
            await transaction.commit()

    def query(self, model: type[ModelT]) -> QueryBuilder[ModelT]:
        """Create a query builder bound to this session and model."""
        from klyro_database.query import QueryBuilder

        return QueryBuilder(self, model)

    async def close(self) -> None:
        """Close the session; uncommitted work is rolled back by SQLAlchemy."""
        if self._closed:
            return
        try:
            await self._session.close()
        finally:
            self._closed = True

    async def __aenter__(self) -> DatabaseSession:
        self._ensure_open()
        return self

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> None:
        await self.close()

    def _ensure_open(self) -> None:
        if self._closed:
            raise TransactionError("Database session is already closed")

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from sqlalchemy import inspect as sa_inspect

from klyro_database import DatabaseManager
from klyro_security.exceptions import SecurityError

__all__ = [
    "DatabaseUserProvider",
    "InMemoryUserProvider",
    "MemoryUser",
    "UserProvider",
]


@runtime_checkable
class UserProvider(Protocol):
    """Adapter between authentication and an application user model."""

    async def retrieve_by_id(self, user_id: str) -> Any | None: ...

    async def retrieve_by_identifier(self, identifier: str) -> Any | None: ...

    def user_id(self, user: Any) -> str: ...

    def identifier(self, user: Any) -> str | None: ...

    def password_hash(self, user: Any) -> str | None: ...

    async def set_password_hash(self, user: Any, password_hash: str) -> None: ...

    def is_active(self, user: Any) -> bool: ...


class DatabaseUserProvider:
    """Generic SQLAlchemy-backed user provider without a hard-coded model.

    The provider reads only configured fields and uses one isolated
    :class:`DatabaseSession` per operation. Password verification remains in the
    authentication manager, so the application owns its password column.
    """

    def __init__(
        self,
        manager: DatabaseManager,
        model: type[Any],
        *,
        id_field: str = "id",
        identifier_field: str = "email",
        password_field: str = "password_hash",
        active_field: str | None = "is_active",
        connection: str | None = None,
    ) -> None:
        if not isinstance(model, type):
            raise SecurityError("user_model must resolve to a class")
        self.manager = manager
        self.model = model
        self.id_field = id_field
        self.identifier_field = identifier_field
        self.password_field = password_field
        self.active_field = active_field
        self.connection = connection
        for field_name in (id_field, identifier_field, password_field):
            if not hasattr(model, field_name):
                raise SecurityError(
                    f"User model {model.__name__} has no mapped field {field_name!r}"
                )

    def _identifier_value(self, value: str) -> Any:
        primary_key = tuple(sa_inspect(self.model).primary_key)
        if len(primary_key) != 1:
            return value
        python_type = primary_key[0].type.python_type
        if python_type is str:
            return str(value)
        try:
            return python_type(value)
        except (TypeError, ValueError):
            return value

    async def retrieve_by_id(self, user_id: str) -> Any | None:
        async with self.manager.session(self.connection) as session:
            return await session.query(self.model).find(self._identifier_value(user_id))

    async def retrieve_by_identifier(self, identifier: str) -> Any | None:
        column = getattr(self.model, self.identifier_field)
        async with self.manager.session(self.connection) as session:
            return await session.query(self.model).where(column == identifier).first()

    def user_id(self, user: Any) -> str:
        value = getattr(user, self.id_field, None)
        if value is None:
            raise SecurityError(f"User has no {self.id_field!r} value")
        return str(value)

    def identifier(self, user: Any) -> str | None:
        value = getattr(user, self.identifier_field, None)
        return None if value is None else str(value)

    def password_hash(self, user: Any) -> str | None:
        value = getattr(user, self.password_field, None)
        return None if value is None else str(value)

    async def set_password_hash(self, user: Any, password_hash: str) -> None:
        user_id = self.user_id(user)
        async with self.manager.transaction(self.connection) as session:
            stored = await session.query(self.model).find(self._identifier_value(user_id))
            if stored is None:
                raise SecurityError(f"User {user_id!r} no longer exists")
            setattr(stored, self.password_field, password_hash)
            await session.flush()

    def is_active(self, user: Any) -> bool:
        if self.active_field is None:
            return True
        return bool(getattr(user, self.active_field, True))


@dataclass(slots=True)
class MemoryUser:
    id: int
    email: str
    password_hash: str
    is_active: bool = True
    data: dict[str, Any] = field(default_factory=dict)


class InMemoryUserProvider:
    """Deterministic development/test user provider."""

    def __init__(self) -> None:
        self._users: dict[str, MemoryUser] = {}
        self._lock = asyncio.Lock()
        self._next_id = 1

    async def add(
        self,
        identifier: str,
        password_hash: str,
        *,
        active: bool = True,
        **data: Any,
    ) -> MemoryUser:
        async with self._lock:
            user = MemoryUser(
                id=self._next_id,
                email=identifier,
                password_hash=password_hash,
                is_active=active,
                data=dict(data),
            )
            self._next_id += 1
            self._users[str(user.id)] = user
            return user

    async def retrieve_by_id(self, user_id: str) -> Any | None:
        async with self._lock:
            return self._users.get(str(user_id))

    async def retrieve_by_identifier(self, identifier: str) -> Any | None:
        async with self._lock:
            for user in self._users.values():
                if user.email == identifier:
                    return user
            return None

    def user_id(self, user: Any) -> str:
        return str(user.id)

    def identifier(self, user: Any) -> str | None:
        value = getattr(user, "email", None)
        return None if value is None else str(value)

    def password_hash(self, user: Any) -> str | None:
        value = getattr(user, "password_hash", None)
        return None if value is None else str(value)

    async def set_password_hash(self, user: Any, password_hash: str) -> None:
        async with self._lock:
            user.password_hash = password_hash

    def is_active(self, user: Any) -> bool:
        return bool(getattr(user, "is_active", True))

from __future__ import annotations

from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from typing import Any

__all__ = [
    "Principal",
    "bind_principal",
    "current_principal",
    "current_user",
    "reset_principal",
]

_principal: ContextVar[Principal | None] = ContextVar("klyro_principal", default=None)


@dataclass(frozen=True, slots=True)
class Principal:
    """An authenticated identity resolved by one authentication guard."""

    id: str
    user: Any = field(repr=False)
    guard: str = "session"
    roles: frozenset[str] = frozenset()
    permissions: frozenset[str] = frozenset()

    @property
    def is_authenticated(self) -> bool:
        return bool(self.id)


def current_principal() -> Principal | None:
    """Return the principal bound to the current context, if any."""
    return _principal.get()


def current_user() -> Any:
    """Return the user object bound to the current context, if any."""
    principal = _principal.get()
    return None if principal is None else principal.user


def bind_principal(principal: Principal | None) -> Token[Principal | None]:
    """Bind a principal to the current context and return the reset token."""
    return _principal.set(principal)


def reset_principal(token: Token[Principal | None]) -> None:
    """Restore the previous principal context."""
    _principal.reset(token)

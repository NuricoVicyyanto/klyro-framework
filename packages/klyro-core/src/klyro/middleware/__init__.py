from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Protocol, TypeAlias

from klyro.http import Request, Response

__all__ = ["Middleware", "MiddlewareLike", "NextHandler"]


class Middleware(Protocol):
    """A request/response middleware object."""

    async def handle(
        self,
        request: Request,
        call_next: NextHandler,
    ) -> Response: ...


NextHandler: TypeAlias = Callable[[Request], Awaitable[Response]]
MiddlewareCallable: TypeAlias = Callable[[Request, NextHandler], Awaitable[Response]]
MiddlewareLike: TypeAlias = Middleware | MiddlewareCallable

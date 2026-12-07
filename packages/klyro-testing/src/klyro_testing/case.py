from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Any, ClassVar, TypeVar

from klyro import Application, Container
from klyro_testing.client import TestClient

__all__ = ["ApplicationTestCase", "KlyroTestCase", "override_dependency"]

T = TypeVar("T")


class KlyroTestCase:
    """Small async test-case helper; it does not replace pytest."""

    app: Application | None = None
    client_kwargs: ClassVar[dict[str, Any]] = {}

    def create_app(self) -> Application:
        raise NotImplementedError("KlyroTestCase subclasses must implement create_app()")

    def get_app(self) -> Application:
        if self.app is None:
            self.app = self.create_app()
        return self.app

    async def async_setup(self) -> None:
        return None

    async def async_teardown(self) -> None:
        return None

    @asynccontextmanager
    async def client(self, **kwargs: Any) -> AsyncIterator[TestClient]:
        options = dict(self.client_kwargs)
        options.update(kwargs)
        async with TestClient(self.get_app(), **options) as client:
            yield client

    @contextmanager
    def override(self, abstract: Any, value: T) -> Iterator[Container]:
        with self.get_app().container.override_context(abstract, value) as container:
            yield container

    @asynccontextmanager
    async def running(self) -> AsyncIterator[TestClient]:
        await self.async_setup()
        try:
            async with self.client() as client:
                yield client
        finally:
            await self.async_teardown()


ApplicationTestCase = KlyroTestCase


@contextmanager
def override_dependency(app: Application, abstract: Any, value: T) -> Iterator[Application]:
    """Temporarily replace one container binding in a test."""
    with app.container.override_context(abstract, value):
        yield app

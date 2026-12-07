from __future__ import annotations

import importlib
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest

from klyro import Application
from klyro_testing.client import TestClient

__all__ = ["klyro_app", "klyro_client", "running_app"]


def _import_application(import_string: str, root: Path) -> Application:
    module_name, separator, attribute = import_string.partition(":")
    if not separator or not module_name or not attribute:
        raise RuntimeError('KLYRO_TEST_APP must use "module:attribute" syntax')
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    module = importlib.import_module(module_name)
    value: Any = module
    for part in attribute.split("."):
        value = getattr(value, part)
    if not isinstance(value, Application):
        raise RuntimeError(f"{import_string!r} did not resolve to a Klyro Application")
    return value


@pytest.fixture
def klyro_app() -> Application:
    """Load the test application from ``KLYRO_TEST_APP`` or bootstrap.app:app."""
    import_string = os.getenv("KLYRO_TEST_APP", "bootstrap.app:app")
    return _import_application(import_string, Path.cwd())


@pytest.fixture
async def klyro_client(klyro_app: Application) -> AsyncIterator[TestClient]:
    async with TestClient(klyro_app) as client:
        yield client


@asynccontextmanager
async def running_app(app: Application) -> AsyncIterator[TestClient]:
    async with TestClient(app) as client:
        yield client

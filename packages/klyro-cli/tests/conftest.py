from __future__ import annotations

import os
import sys
from collections.abc import Iterator

import pytest

_PROJECT_PACKAGES = ("app", "bootstrap", "config", "routes")


@pytest.fixture(autouse=True)
def isolate_cli_state() -> Iterator[None]:
    """Restore process-global import and environment state after CLI tests."""
    original_path = list(sys.path)
    original_environment = dict(os.environ)
    yield
    sys.path[:] = original_path
    os.environ.clear()
    os.environ.update(original_environment)
    for name in list(sys.modules):
        if name in _PROJECT_PACKAGES or name.startswith(tuple(f"{p}." for p in _PROJECT_PACKAGES)):
            del sys.modules[name]

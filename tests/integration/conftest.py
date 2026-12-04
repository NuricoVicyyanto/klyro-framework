from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from klyro import Application
from klyro_cli.loader import load_application

_PROJECT_PACKAGES = ("app", "bootstrap", "config", "routes")


_GENERATED_ENV_KEYS = {
    "APP_NAME",
    "APP_ENV",
    "APP_DEBUG",
    "APP_HOST",
    "APP_PORT",
    "APP_URL",
    "KLYRO_ENV",
    "LOG_LEVEL",
    "CACHE_DRIVER",
    "CACHE_PREFIX",
    "DATABASE_URL",
    "DB_ECHO",
}


@pytest.fixture(scope="module")
def generated_project(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    original_environment = dict(os.environ)
    for key in _GENERATED_ENV_KEYS:
        os.environ.pop(key, None)
    try:
        root = tmp_path_factory.mktemp("klyro-acceptance")
        result = subprocess.run(
            [sys.executable, "-m", "klyro_cli.main", "new", "hello-world"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        project = root / "hello-world"
        assert project.is_dir()
        yield project
    finally:
        os.environ.clear()
        os.environ.update(original_environment)


@pytest.fixture(scope="module")
def application(generated_project: Path) -> Application:
    return load_application("bootstrap.app:app", generated_project)


@pytest.fixture(autouse=True)
def restore_process_state() -> Iterator[None]:
    original_path = list(sys.path)
    original_environment = dict(os.environ)
    yield
    sys.path[:] = original_path
    os.environ.clear()
    os.environ.update(original_environment)
    for name in list(sys.modules):
        if name in _PROJECT_PACKAGES or name.startswith(tuple(f"{p}." for p in _PROJECT_PACKAGES)):
            del sys.modules[name]

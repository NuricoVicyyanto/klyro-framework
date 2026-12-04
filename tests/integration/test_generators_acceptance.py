from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def generator_project(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    original_environment = dict(os.environ)
    for key in (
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
    ):
        os.environ.pop(key, None)
    try:
        root = tmp_path_factory.mktemp("klyro-generators")
        result = subprocess.run(
            [sys.executable, "-m", "klyro_cli.main", "new", "generated-app"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        yield root / "generated-app"
    finally:
        os.environ.clear()
        os.environ.update(original_environment)


def _command(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "klyro_cli.main", *args],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_generators_produce_a_clean_project(generator_project: Path) -> None:
    generated = [
        ("make:controller", "invoice"),
        ("make:service", "billing"),
        ("make:middleware", "audit"),
        ("make:provider", "reporting"),
        ("make:exception", "payment"),
        ("make:model", "note"),
    ]
    for command, name in generated:
        result = _command(generator_project, command, name)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "Created app/" in result.stdout

    expected_files = (
        "app/controllers/invoice_controller.py",
        "app/services/billing_service.py",
        "app/middleware/audit_middleware.py",
        "app/providers/reporting_service_provider.py",
        "app/exceptions/payment_exception.py",
        "app/models/note.py",
    )
    for relative in expected_files:
        assert (generator_project / relative).is_file(), relative

    for command in (
        [sys.executable, "-m", "ruff", "check", "."],
        [sys.executable, "-m", "ruff", "format", "--check", "."],
        [sys.executable, "-m", "mypy"],
        [sys.executable, "-m", "pytest", "-q"],
    ):
        result = subprocess.run(
            command,
            cwd=generator_project,
            capture_output=True,
            text=True,
            timeout=180,
        )
        assert result.returncode == 0, f"{command}: {result.stdout}{result.stderr}"


def test_generator_file_protection_and_non_interactive_mode(generator_project: Path) -> None:
    duplicate = _command(generator_project, "make:controller", "invoice")
    missing_name = _command(generator_project, "make:service", "--no-interaction")

    assert duplicate.returncode != 0
    assert "already exists" in duplicate.stdout + duplicate.stderr
    assert missing_name.returncode != 0
    assert "non-interactive" in missing_name.stdout + missing_name.stderr

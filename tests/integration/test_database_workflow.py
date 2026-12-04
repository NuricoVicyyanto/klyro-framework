from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

_ENV_KEYS = (
    "APP_NAME",
    "APP_ENV",
    "APP_DEBUG",
    "APP_HOST",
    "APP_PORT",
    "APP_URL",
    "KLYRO_ENV",
    "DATABASE_URL",
    "DB_ECHO",
    "DB_POOL_SIZE",
    "DB_MAX_OVERFLOW",
    "DB_POOL_TIMEOUT",
    "DB_POOL_RECYCLE",
    "DB_QUERY_TIMEOUT",
    "DB_HEALTH_CHECK",
    "LOG_LEVEL",
    "CACHE_DRIVER",
    "CACHE_PREFIX",
)


@pytest.fixture(scope="module")
def database_project(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    original_environment = dict(os.environ)
    for key in _ENV_KEYS:
        os.environ.pop(key, None)
    try:
        root = tmp_path_factory.mktemp("klyro-database-workflow")
        result = subprocess.run(
            [sys.executable, "-m", "klyro_cli.main", "new", "database-app"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        yield root / "database-app"
    finally:
        os.environ.clear()
        os.environ.update(original_environment)


def _cli(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "klyro_cli.main", *args],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=180,
    )


def _sqlite_tables(project: Path) -> set[str]:
    connection = sqlite3.connect(project / "database" / "database.sqlite")
    try:
        rows = connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    finally:
        connection.close()
    return {str(row[0]) for row in rows}


def test_model_migration_seed_and_destructive_workflow(database_project: Path) -> None:
    model = _cli(database_project, "make:model", "Note")
    assert model.returncode == 0, model.stdout + model.stderr
    assert (database_project / "app/models/note.py").is_file()

    migration = _cli(database_project, "make:migration", "create_notes_table")
    assert migration.returncode == 0, migration.stdout + migration.stderr
    assert "Created database/migrations/versions/" in migration.stdout

    migrated = _cli(database_project, "migrate")
    assert migrated.returncode == 0, migrated.stdout + migrated.stderr
    assert {"notes", "alembic_version"} <= _sqlite_tables(database_project)

    status = _cli(database_project, "migrate:status")
    assert status.returncode == 0, status.stdout + status.stderr
    assert "up to date" in status.stdout

    seeder = database_project / "database" / "seeders" / "note_seeder.py"
    seeder.write_text(
        '''"""Seed notes."""

from __future__ import annotations

from klyro_database import DatabaseSeeder

from app.models.note import Note


class NoteSeeder(DatabaseSeeder):
    """Insert a deterministic note."""

    async def run(self) -> None:
        await self.session.query(Note).create(name="Seeded note")
''',
        encoding="utf-8",
    )
    seeded = _cli(database_project, "db:seed", "--seeder", "NoteSeeder")
    assert seeded.returncode == 0, seeded.stdout + seeded.stderr
    assert "Ran 1 seeder(s)." in seeded.stdout

    connection = sqlite3.connect(database_project / "database" / "database.sqlite")
    try:
        names = connection.execute("SELECT name FROM notes").fetchall()
    finally:
        connection.close()
    assert names == [("Seeded note",)]

    rolled_back = _cli(database_project, "migrate:rollback", "--force")
    assert rolled_back.returncode == 0, rolled_back.stdout + rolled_back.stderr
    assert "notes" not in _sqlite_tables(database_project)

    fresh = _cli(database_project, "migrate:fresh", "--force")
    assert fresh.returncode == 0, fresh.stdout + fresh.stderr
    assert {"notes", "alembic_version"} <= _sqlite_tables(database_project)

    reset = _cli(database_project, "migrate:reset", "--force")
    assert reset.returncode == 0, reset.stdout + reset.stderr
    assert "notes" not in _sqlite_tables(database_project)

    remigrated = _cli(database_project, "migrate")
    assert remigrated.returncode == 0, remigrated.stdout + remigrated.stderr
    assert _cli(database_project, "migrate:status").returncode == 0


def test_destructive_migrations_require_force_in_production(database_project: Path) -> None:
    env_file = database_project / ".env"
    env_file.write_text("APP_ENV=production\n", encoding="utf-8")
    try:
        result = _cli(database_project, "migrate:reset")
    finally:
        env_file.unlink(missing_ok=True)

    assert result.returncode != 0
    assert "requires --force approval" in result.stdout + result.stderr


def test_database_workflow_project_passes_quality_checks(database_project: Path) -> None:
    for command in (
        [sys.executable, "-m", "ruff", "check", "."],
        [sys.executable, "-m", "ruff", "format", "--check", "."],
        [sys.executable, "-m", "mypy"],
        [sys.executable, "-m", "pytest", "-q"],
    ):
        result = subprocess.run(
            command,
            cwd=database_project,
            capture_output=True,
            text=True,
            timeout=180,
        )
        assert result.returncode == 0, f"{command}: {result.stdout}{result.stderr}"

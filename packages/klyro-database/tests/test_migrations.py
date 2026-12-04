from __future__ import annotations

from pathlib import Path

import pytest

from klyro_database import (
    DatabaseManager,
    MigrationManager,
    MigrationSafetyError,
)


def _manager(tmp_path: Path) -> DatabaseManager:
    return DatabaseManager.from_config({"url": f"sqlite+aiosqlite:///{tmp_path / 'migrations.db'}"})


def _project(tmp_path: Path) -> Path:
    (tmp_path / "app" / "models").mkdir(parents=True)
    (tmp_path / "app" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "app" / "models" / "__init__.py").write_text("", encoding="utf-8")
    return tmp_path


def test_migration_environment_initialization(tmp_path: Path) -> None:
    project = _project(tmp_path)
    migrations = MigrationManager(project, _manager(tmp_path))

    assert migrations.is_initialized is False
    migrations.initialize()
    migrations.initialize()

    assert migrations.is_initialized is True
    assert (project / "database/migrations/env.py").is_file()
    assert (project / "database/migrations/script.py.mako").is_file()
    assert migrations.versions_dir.is_dir()


def test_migration_upgrade_status_rollback_and_fresh(tmp_path: Path) -> None:
    project = _project(tmp_path)
    migrations = MigrationManager(project, _manager(tmp_path))

    revision = migrations.make_migration("empty baseline", autogenerate=False)
    assert revision.is_file()
    assert migrations.status().current is None

    migrations.migrate()
    status = migrations.status()
    assert status.current == status.head
    assert status.is_up_to_date is True

    migrations.rollback(allow_destructive=True)
    assert migrations.status().current is None

    migrations.migrate()
    migrations.fresh(allow_destructive=True)
    assert migrations.status().is_up_to_date is True


def test_destructive_migrations_require_explicit_approval(tmp_path: Path) -> None:
    project = _project(tmp_path)
    migrations = MigrationManager(project, _manager(tmp_path))

    with pytest.raises(MigrationSafetyError, match="approval"):
        migrations.rollback()
    with pytest.raises(MigrationSafetyError, match="approval"):
        migrations.reset()
    with pytest.raises(MigrationSafetyError, match="approval"):
        migrations.fresh()
    with pytest.raises(Exception, match="positive"):
        migrations.rollback(steps=0, allow_destructive=True)
    with pytest.raises(Exception, match="non-empty"):
        migrations.make_migration("")


def test_migration_errors_redact_database_passwords(tmp_path: Path) -> None:
    project = _project(tmp_path)
    manager = DatabaseManager.from_config(
        {"url": ("postgresql+asyncpg://app:super-secret@localhost/database")}
    )
    migrations = MigrationManager(project, manager)

    error = migrations._error(
        "Migrate",
        RuntimeError("connection failed for super-secret"),
    )

    assert "super-secret" not in str(error)
    assert "**********" in str(error)


def test_multiple_revision_history_and_step_rollback(tmp_path: Path) -> None:
    project = _project(tmp_path)
    migrations = MigrationManager(project, _manager(tmp_path))

    migrations.make_migration("first revision", autogenerate=False)
    migrations.make_migration("second revision", autogenerate=False)
    before = migrations.status()
    assert before.current is None
    assert before.head is not None

    migrations.migrate()
    migrated = migrations.status()
    assert migrated.current == migrated.head

    migrations.rollback(steps=2, allow_destructive=True)
    assert migrations.status().current is None

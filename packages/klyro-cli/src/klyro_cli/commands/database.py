from __future__ import annotations

import asyncio
from pathlib import Path

import click

from klyro import Application, ConfigurationError
from klyro_cli.loader import ApplicationLoadError, load_application
from klyro_database import (
    DatabaseError,
    DatabaseManager,
    MigrationError,
    MigrationManager,
    SeederError,
    SeederRunner,
    discover_seeders,
)

DEFAULT_APP = "bootstrap.app:app"

__all__ = [
    "db_seed_command",
    "make_migration_command",
    "migrate_command",
    "migrate_fresh_command",
    "migrate_reset_command",
    "migrate_rollback_command",
    "migrate_status_command",
]


def _load_app() -> tuple[Application, Path]:
    root = Path.cwd()
    try:
        application = load_application(DEFAULT_APP, root)
    except ApplicationLoadError as exc:
        raise click.ClickException(str(exc)) from exc
    return application, root


def _manager(application: Application) -> DatabaseManager:
    try:
        return DatabaseManager.from_config(application.config, environment=application.environment)
    except DatabaseError as exc:
        raise click.ClickException(str(exc)) from exc


def _migration_manager(
    application: Application,
    project_root: Path,
    connection: str | None,
) -> MigrationManager:
    return MigrationManager(
        project_root,
        _manager(application),
        connection=connection,
    )


def _profile(application: Application) -> str:
    if application.environment is not None:
        return application.environment.profile.value
    try:
        return application.config.get_str("app.env", "development")
    except ConfigurationError:
        return "development"


def _approve_destructive(application: Application, action: str, force: bool) -> None:
    if _profile(application) == "production" and not force:
        raise click.ClickException(f"{action} in production requires --force approval")
    if not force:
        click.confirm(f"{action} is destructive. Continue?", abort=True)


def _migration_exception(exc: Exception) -> click.ClickException:
    return click.ClickException(str(exc))


@click.command("make:migration")
@click.argument("name")
@click.option("--connection", default=None, help="Database connection name.")
@click.option(
    "--no-autogenerate",
    is_flag=True,
    help="Create an empty revision instead of comparing model metadata.",
)
def make_migration_command(name: str, connection: str | None, no_autogenerate: bool) -> None:
    """Create an Alembic migration under database/migrations/versions."""
    application, project_root = _load_app()
    migrations = _migration_manager(application, project_root, connection)
    try:
        path = migrations.make_migration(name, autogenerate=not no_autogenerate)
    except MigrationError as exc:
        raise _migration_exception(exc) from exc
    click.echo(f"Created {path.relative_to(project_root).as_posix()}")


@click.command("migrate")
@click.option("--connection", default=None, help="Database connection name.")
@click.option("--revision", default="head", show_default=True, help="Target revision.")
def migrate_command(connection: str | None, revision: str) -> None:
    """Apply pending migrations."""
    application, project_root = _load_app()
    migrations = _migration_manager(application, project_root, connection)
    try:
        migrations.migrate(revision)
    except MigrationError as exc:
        raise _migration_exception(exc) from exc
    click.echo(f"Migrated {migrations.connection} to {revision}.")


@click.command("migrate:status")
@click.option("--connection", default=None, help="Database connection name.")
def migrate_status_command(connection: str | None) -> None:
    """Show the current database revision and migration head."""
    application, project_root = _load_app()
    migrations = _migration_manager(application, project_root, connection)
    try:
        status = migrations.status()
    except MigrationError as exc:
        raise _migration_exception(exc) from exc
    click.echo(f"Current: {status.current or '(none)'}")
    click.echo(f"Head:    {status.head or '(none)'}")
    click.echo("Status:  up to date" if status.is_up_to_date else "Status:  pending migrations")


@click.command("migrate:rollback")
@click.option("--connection", default=None, help="Database connection name.")
@click.option("--steps", type=click.IntRange(1, 1000), default=1, show_default=True)
@click.option("--force", is_flag=True, help="Approve destructive migration without prompting.")
def migrate_rollback_command(connection: str | None, steps: int, force: bool) -> None:
    """Roll back the most recent migration(s)."""
    application, project_root = _load_app()
    _approve_destructive(application, "Migration rollback", force)
    migrations = _migration_manager(application, project_root, connection)
    try:
        migrations.rollback(steps=steps, allow_destructive=True)
    except MigrationError as exc:
        raise _migration_exception(exc) from exc
    click.echo(f"Rolled back {steps} migration(s).")


@click.command("migrate:reset")
@click.option("--connection", default=None, help="Database connection name.")
@click.option("--force", is_flag=True, help="Approve destructive migration without prompting.")
def migrate_reset_command(connection: str | None, force: bool) -> None:
    """Downgrade all migrations to base."""
    application, project_root = _load_app()
    _approve_destructive(application, "Migration reset", force)
    migrations = _migration_manager(application, project_root, connection)
    try:
        migrations.reset(allow_destructive=True)
    except MigrationError as exc:
        raise _migration_exception(exc) from exc
    click.echo("Reset migrations to base.")


@click.command("migrate:fresh")
@click.option("--connection", default=None, help="Database connection name.")
@click.option("--force", is_flag=True, help="Approve destructive migration without prompting.")
def migrate_fresh_command(connection: str | None, force: bool) -> None:
    """Drop all tables and rerun every migration."""
    application, project_root = _load_app()
    _approve_destructive(application, "Fresh migration", force)
    migrations = _migration_manager(application, project_root, connection)
    try:
        migrations.fresh(allow_destructive=True)
    except MigrationError as exc:
        raise _migration_exception(exc) from exc
    click.echo("Fresh migration completed.")


@click.command("db:seed")
@click.option("--connection", default=None, help="Database connection name.")
@click.option("--seeder", "seeder_name", default=None, help="Seeder class name to run.")
def db_seed_command(connection: str | None, seeder_name: str | None) -> None:
    """Run seeders discovered in database/seeders."""
    application, _ = _load_app()
    try:
        seeders = discover_seeders("database.seeders")
    except SeederError as exc:
        raise click.ClickException(str(exc)) from exc

    if seeder_name:
        seeders = tuple(
            seeder
            for seeder in seeders
            if seeder_name
            in {
                seeder.__name__,
                seeder.__qualname__,
                f"{seeder.__module__}.{seeder.__qualname__}",
            }
        )
        if not seeders:
            raise click.ClickException(f"Seeder not found: {seeder_name}")
    if not seeders:
        click.echo("No seeders discovered.")
        return

    manager = _manager(application)
    runner = SeederRunner(manager, connection=connection)

    async def run() -> tuple[str, ...]:
        try:
            await manager.start()
            return await runner.run(seeders)
        finally:
            await manager.close()

    try:
        names = asyncio.run(run())
    except (DatabaseError, SeederError) as exc:
        raise click.ClickException(str(exc)) from exc
    for name in names:
        click.echo(f"Seeded {name}")
    click.echo(f"Ran {len(names)} seeder(s).")

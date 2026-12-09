from __future__ import annotations

import asyncio
import json

# subprocess is used only to invoke the project's pytest runner.
import subprocess  # nosec B404
import sys
from pathlib import Path

import click

from klyro import Application, ContainerError
from klyro_cli.generators import GeneratorError, locate_project_root
from klyro_cli.loader import ApplicationLoadError, load_application
from klyro_database import DatabaseManager
from klyro_testing import Doctor, inspect_routes, safe_config
from klyro_testing.doctor import validate_production_config

DEFAULT_APP = "bootstrap.app:app"

__all__ = [
    "config_check_command",
    "db_check_command",
    "debug_config_command",
    "debug_routes_command",
    "doctor_command",
    "test_command",
]


def _root() -> Path:
    try:
        return locate_project_root()
    except GeneratorError as exc:
        raise click.ClickException(str(exc)) from exc


def _load_app() -> Application:
    try:
        return load_application(DEFAULT_APP, Path.cwd())
    except ApplicationLoadError as exc:
        raise click.ClickException(str(exc)) from exc


@click.command("test")
@click.option("--coverage", is_flag=True, help="Run pytest with application coverage.")
@click.option(
    "--cov-fail-under", type=int, default=None, help="Fail below this coverage percentage."
)
@click.argument("pytest_args", nargs=-1, type=click.UNPROCESSED)
def test_command(coverage: bool, cov_fail_under: int | None, pytest_args: tuple[str, ...]) -> None:
    """Run the project test suite with pytest."""
    root = _root()
    command = [sys.executable, "-m", "pytest", *pytest_args]
    if coverage:
        command.extend(
            [
                "--cov=app",
                "--cov=config",
                "--cov=routes",
                "--cov-report=term-missing",
            ]
        )
        if cov_fail_under is not None:
            command.append(f"--cov-fail-under={cov_fail_under}")
    result = subprocess.run(  # nosec B603
        command,
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.stdout:
        click.echo(result.stdout, nl=False)
    if result.stderr:
        click.echo(result.stderr, nl=False, err=True)
    raise click.exceptions.Exit(result.returncode)


@click.command("doctor")
@click.option("--production", is_flag=True, help="Enable strict production checks.")
@click.option("--json", "as_json", is_flag=True, help="Emit a machine-readable JSON report.")
def doctor_command(production: bool, as_json: bool) -> None:
    """Check the environment, dependencies, and configured services."""
    app: Application | None
    try:
        app = _load_app()
    except click.ClickException:
        app = None
    report = asyncio.run(Doctor(app, project_root=Path.cwd(), production=production).run())
    if as_json:
        click.echo(json.dumps(report.to_dict(), indent=2, sort_keys=True))
    else:
        click.echo(report.render())
    raise click.exceptions.Exit(report.exit_code)


@click.command("config:check")
@click.option("--strict", is_flag=True, help="Validate production hardening rules.")
def config_check_command(strict: bool) -> None:
    """Validate required application configuration without exposing secrets."""
    app = _load_app()
    try:
        app.config.validate({"app.name": str, "server.host": str, "server.port": str})
    except Exception as exc:
        raise click.ClickException(
            f"Configuration check failed: {type(exc).__name__}: {exc}"
        ) from exc
    if not strict:
        click.echo("Configuration OK.")
        return
    checks = validate_production_config(app)
    for check in checks:
        click.echo(f"[{check.status.upper()}] {check.name}: {check.message}")
    if any(check.status == "error" for check in checks):
        raise click.exceptions.Exit(1)
    click.echo("Strict production configuration OK.")


@click.command("db:check")
def db_check_command() -> None:
    """Check every configured database connection."""
    app = _load_app()
    try:
        manager = app.container.resolve(DatabaseManager)
    except ContainerError as exc:
        raise click.ClickException("DatabaseManager is not registered") from exc
    results = asyncio.run(manager.health_check_all())
    failed = False
    for result in results:
        status = "ok" if result.healthy else "fail"
        failed = failed or not result.healthy
        click.echo(
            f"{status} {result.connection} ({result.driver.value})"
            + (f": {result.error}" if result.error else "")
        )
    raise click.exceptions.Exit(1 if failed else 0)


@click.command("debug:routes")
def debug_routes_command() -> None:
    """Print route diagnostics including handlers."""
    app = _load_app()
    for route in inspect_routes(app):
        click.echo(f"{route.method:<7} {route.path:<40} {route.name or '-':<24} {route.handler}")


@click.command("debug:config")
def debug_config_command() -> None:
    """Print redacted configuration for development diagnostics."""
    app = _load_app()
    click.echo(json.dumps(safe_config(app), indent=2, sort_keys=True, default=str))

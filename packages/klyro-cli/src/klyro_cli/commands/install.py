from __future__ import annotations

import shutil
import subprocess  # nosec B404 - used only with an argument list and no shell
import sys
import tomllib
from pathlib import Path

import click

from klyro_cli.generators import GeneratorError, locate_project_root

__all__ = ["install_command"]


def _dependencies(root: Path, no_dev: bool) -> list[str]:
    try:
        metadata = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise click.ClickException(f"Could not read project metadata: {exc}") from exc

    project = metadata.get("project", {})
    dependencies = [item for item in project.get("dependencies", []) if isinstance(item, str)]
    if not no_dev:
        groups = metadata.get("dependency-groups", {})
        development = groups.get("dev", [])
        if isinstance(development, list):
            dependencies.extend(item for item in development if isinstance(item, str))
    if not dependencies:
        raise click.ClickException("No project dependencies were found in pyproject.toml")
    return dependencies


def _command(root: Path, no_dev: bool, frozen: bool) -> list[str]:
    uv = shutil.which("uv")
    if uv is not None:
        command = [uv, "sync"]
        if no_dev:
            command.append("--no-dev")
        if frozen:
            command.append("--frozen")
        return command
    command = [sys.executable, "-m", "pip", "install", *_dependencies(root, no_dev)]
    if frozen:
        click.echo("--frozen is ignored without uv; pip will resolve current constraints.")
    return command


@click.command("install")
@click.option("--no-dev", is_flag=True, help="Install runtime dependencies only (uv).")
@click.option("--frozen", is_flag=True, help="Require the existing lockfile (uv).")
@click.option("--dry-run", is_flag=True, help="Print the command without running it.")
def install_command(no_dev: bool, frozen: bool, dry_run: bool) -> None:
    """Install the current application's dependencies."""
    try:
        root = locate_project_root()
    except GeneratorError as exc:
        raise click.ClickException(str(exc)) from exc

    command = _command(root, no_dev, frozen)
    rendered = " ".join(command)
    click.echo(f"Project: {root}")
    click.echo(f"Command: {rendered}")
    if dry_run:
        return

    try:
        result = subprocess.run(command, cwd=root, check=False)  # nosec B603 - trusted argv, no shell
    except OSError as exc:
        raise click.ClickException(f"Could not start installer: {exc}") from exc
    if result.returncode != 0:
        raise click.ClickException(
            f"Dependency installation failed with exit code {result.returncode}"
        )
    click.echo("Dependencies installed.")

from __future__ import annotations

from pathlib import Path

import click
import pytest
from click.testing import CliRunner

from klyro_cli.commands import create_default_registry
from klyro_cli.main import build_cli, cli
from klyro_cli.registry import CommandRegistrationError, CommandRegistry
from klyro_cli.testing import invoke_cli


@click.command("custom")
def custom_command() -> None:
    """A custom test command."""
    click.echo("custom-command")


def test_default_registry_discovers_commands() -> None:
    registry = create_default_registry()

    assert registry.names == (
        "new",
        "install",
        "serve",
        "route:list",
        "about",
        "make:controller",
        "make:service",
        "make:middleware",
        "make:provider",
        "make:exception",
        "make:model",
        "make:policy",
        "make:resource",
        "make:auth",
        "make:api-controller",
        "make:view",
        "make:migration",
        "migrate",
        "migrate:status",
        "migrate:rollback",
        "migrate:reset",
        "migrate:fresh",
        "db:seed",
        "cache:clear",
        "queue:work",
        "queue:failed",
        "queue:retry",
        "queue:flush",
        "schedule:run",
        "schedule:list",
        "api:docs",
        "test",
        "doctor",
        "config:check",
        "db:check",
        "debug:routes",
        "debug:config",
        "benchmark",
        "view:clear",
        "assets:build",
        "assets:dev",
        "assets:manifest",
    )
    assert len(registry) == 42
    assert "new" in registry
    assert registry.get("new") is not None
    assert registry.get("missing") is None
    assert [command.name for command in registry] == list(registry.names)


def test_registry_rejects_duplicates_and_invalid_commands() -> None:
    registry = CommandRegistry([custom_command])

    with pytest.raises(CommandRegistrationError, match="already registered"):
        registry.register(custom_command)
    with pytest.raises(CommandRegistrationError, match="Only Click"):
        registry.register(object())  # type: ignore[arg-type]

    unnamed = click.Command(name=None)
    with pytest.raises(CommandRegistrationError, match="non-empty"):
        registry.register(unnamed)


def test_build_cli_supports_isolated_custom_registries() -> None:
    custom_cli = build_cli(CommandRegistry([custom_command]))

    result = CliRunner().invoke(custom_cli, ["custom"])
    help_result = CliRunner().invoke(custom_cli, ["--help"])

    assert result.exit_code == 0
    assert result.output == "custom-command\n"
    assert "custom" in help_result.output
    assert "new" not in help_result.output


def test_default_cli_lists_generators_and_commands() -> None:
    result = CliRunner().invoke(cli, ["--help"])

    assert result.exit_code == 0
    for command in (
        "new",
        "install",
        "serve",
        "route:list",
        "about",
        "make:controller",
        "make:service",
        "make:middleware",
        "make:provider",
        "make:exception",
        "make:model",
        "make:policy",
        "make:resource",
        "make:auth",
        "make:api-controller",
        "make:view",
        "make:migration",
        "migrate",
        "migrate:status",
        "migrate:rollback",
        "migrate:reset",
        "migrate:fresh",
        "db:seed",
        "cache:clear",
        "queue:work",
        "queue:failed",
        "queue:retry",
        "queue:flush",
        "schedule:run",
        "schedule:list",
        "api:docs",
        "test",
        "doctor",
        "config:check",
        "db:check",
        "debug:routes",
        "debug:config",
        "benchmark",
        "view:clear",
        "assets:build",
        "assets:dev",
        "assets:manifest",
    ):
        assert command in result.output


def test_invoke_cli_changes_and_restores_working_directory(tmp_path: Path) -> None:
    original = Path.cwd()

    result = invoke_cli(["new", "demo"], cwd=tmp_path)

    assert result.exit_code == 0, result.output
    assert (tmp_path / "demo" / "bootstrap" / "app.py").is_file()
    assert Path.cwd() == original


def test_invoke_cli_can_capture_command_results() -> None:
    result = invoke_cli(["--version"])

    assert result.exit_code == 0
    assert result.output.startswith("Klyro ")

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

import click

from klyro_cli.generators import GeneratorError, generate, generate_auth

_Function = TypeVar("_Function", bound=Callable[..., Any])

__all__ = [
    "make_auth_command",
    "make_controller_command",
    "make_exception_command",
    "make_middleware_command",
    "make_model_command",
    "make_policy_command",
    "make_provider_command",
    "make_service_command",
]

_LABELS = {
    "controller": "Controller",
    "service": "Service",
    "middleware": "Middleware",
    "provider": "Provider",
    "exception": "Exception",
    "model": "Model",
    "policy": "Policy",
    "resource": "Resource",
    "api_controller": "API controller",
}


def _resolve_name(kind: str, name: str | None, no_interaction: bool) -> str:
    if name:
        return name
    label = _LABELS[kind]
    if no_interaction:
        raise click.ClickException(f"{label} name is required in non-interactive mode")
    try:
        return click.prompt(f"{label} name", type=str)
    except click.Abort as exc:
        raise click.ClickException(
            f"{label} name is required when interactive input is unavailable"
        ) from exc


def _run(kind: str, name: str | None, force: bool, no_interaction: bool) -> None:
    resolved_name = _resolve_name(kind, name, no_interaction)
    try:
        artifact = generate(kind, resolved_name, force=force)
    except GeneratorError as exc:
        raise click.ClickException(str(exc)) from exc

    action = "Updated" if artifact.overwritten else "Created"
    click.echo(f"{action} {artifact.relative_path} ({artifact.class_name})")
    click.echo(f"  {artifact.hint}")


def _generator_options(function: _Function) -> _Function:
    function = click.argument("name", required=False)(function)
    function = click.option(
        "--force",
        is_flag=True,
        help="Overwrite an existing generated file.",
    )(function)
    function = click.option(
        "--no-interaction",
        is_flag=True,
        help="Fail instead of prompting when NAME is omitted.",
    )(function)
    return function


@click.command("make:controller")
@_generator_options
def make_controller_command(
    name: str | None,
    force: bool,
    no_interaction: bool,
) -> None:
    """Create a controller in app/controllers."""
    _run("controller", name, force, no_interaction)


@click.command("make:service")
@_generator_options
def make_service_command(name: str | None, force: bool, no_interaction: bool) -> None:
    """Create a service in app/services."""
    _run("service", name, force, no_interaction)


@click.command("make:middleware")
@_generator_options
def make_middleware_command(name: str | None, force: bool, no_interaction: bool) -> None:
    """Create middleware in app/middleware."""
    _run("middleware", name, force, no_interaction)


@click.command("make:provider")
@_generator_options
def make_provider_command(name: str | None, force: bool, no_interaction: bool) -> None:
    """Create a service provider in app/providers."""
    _run("provider", name, force, no_interaction)


@click.command("make:exception")
@_generator_options
def make_exception_command(name: str | None, force: bool, no_interaction: bool) -> None:
    """Create an application exception in app/exceptions."""
    _run("exception", name, force, no_interaction)


@click.command("make:model")
@_generator_options
def make_model_command(name: str | None, force: bool, no_interaction: bool) -> None:
    """Create an ORM model in app/models."""
    _run("model", name, force, no_interaction)


@click.command("make:policy")
@_generator_options
def make_policy_command(name: str | None, force: bool, no_interaction: bool) -> None:
    """Create an authorization policy in app/policies."""
    _run("policy", name, force, no_interaction)


@click.command("make:resource")
@_generator_options
def make_resource_command(name: str | None, force: bool, no_interaction: bool) -> None:
    """Create an API resource in app/resources."""
    _run("resource", name, force, no_interaction)


@click.command("make:api-controller")
@_generator_options
def make_api_controller_command(
    name: str | None,
    force: bool,
    no_interaction: bool,
) -> None:
    """Create an API controller in app/controllers/api."""
    _run("api_controller", name, force, no_interaction)


@click.command("make:auth")
@click.option("--force", is_flag=True, help="Overwrite existing auth scaffold files.")
def make_auth_command(force: bool) -> None:
    """Create a minimal authentication scaffold."""
    try:
        scaffold = generate_auth(force=force)
    except GeneratorError as exc:
        raise click.ClickException(str(exc)) from exc
    action = "Updated" if scaffold.overwritten else "Created"
    for artifact in scaffold.artifacts:
        click.echo(f"{action} {artifact.relative_path}")
    click.echo("  Register AuthServiceProvider from app.providers at bootstrap.")

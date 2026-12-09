from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import click

from klyro_cli.loader import ApplicationLoadError, load_application

DEFAULT_APP = "bootstrap.app:app"


def _handler_name(handler: Callable[..., Any]) -> str:
    module = getattr(handler, "__module__", None)
    qualname = getattr(handler, "__qualname__", None)
    if isinstance(module, str) and isinstance(qualname, str):
        return f"{module}.{qualname}"
    return repr(handler)


@click.command("route:list")
@click.option(
    "--app",
    "app_path",
    default=DEFAULT_APP,
    show_default=True,
    help='Application import path ("module:attribute").',
)
@click.option("--json", "as_json", is_flag=True, help="Emit a machine-readable JSON report.")
def route_list_command(app_path: str, as_json: bool) -> None:
    """List every registered route."""
    try:
        application = load_application(app_path, Path.cwd())
    except ApplicationLoadError as exc:
        raise click.ClickException(str(exc)) from exc

    routes = application.router.routes
    if as_json:
        payload = {
            "app": app_path,
            "count": len(routes),
            "routes": [
                {
                    "method": route.method,
                    "path": route.path,
                    "name": route.name,
                    "handler": _handler_name(route.handler),
                }
                for route in routes
            ],
        }
        click.echo(json.dumps(payload, indent=2, sort_keys=True))
        return

    if not routes:
        click.echo("No routes registered.")
        return

    method_width = max(len("METHOD"), *(len(route.method) for route in routes))
    path_width = max(len("PATH"), *(len(route.path) for route in routes))
    click.echo(f"{'METHOD':<{method_width}}  {'PATH':<{path_width}}  HANDLER")
    click.echo(f"{'-' * method_width}  {'-' * path_width}  {'-' * 40}")
    for route in routes:
        click.echo(
            f"{route.method:<{method_width}}  {route.path:<{path_width}}  "
            f"{_handler_name(route.handler)}"
        )

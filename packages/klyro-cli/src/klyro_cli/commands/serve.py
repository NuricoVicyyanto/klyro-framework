from __future__ import annotations

from pathlib import Path

import click
import uvicorn

from klyro import ConfigurationError, Environment
from klyro_cli.loader import ApplicationLoadError, load_application

DEFAULT_APP = "bootstrap.app:app"


@click.command("serve")
@click.option("--host", default=None, help="Bind host. Defaults to server.host.")
@click.option(
    "--port",
    type=click.IntRange(1, 65535),
    default=None,
    help="Bind port. Defaults to server.port.",
)
@click.option("--reload", is_flag=True, help="Reload when source files change.")
@click.option(
    "--app",
    "app_path",
    default=DEFAULT_APP,
    show_default=True,
    help='Application import path ("module:attribute").',
)
def serve_command(
    host: str | None,
    port: int | None,
    reload: bool,
    app_path: str,
) -> None:
    """Run the application with the Uvicorn development server."""
    project_root = Path.cwd()
    try:
        environment = Environment(env_file=project_root / ".env")
        environment.apply_to_environ()
    except ConfigurationError as exc:
        raise click.ClickException(f"Invalid environment configuration: {exc}") from exc

    try:
        application = load_application(app_path, project_root)
    except ApplicationLoadError as exc:
        raise click.ClickException(str(exc)) from exc

    try:
        resolved_host: str = (
            host if host is not None else application.config.get_str("server.host", "127.0.0.1")
        )
        resolved_port: int = (
            port if port is not None else application.config.get_int("server.port", 8000)
        )
    except ConfigurationError as exc:
        raise click.ClickException(f"Invalid server configuration: {exc}") from exc

    click.echo(f"Serving {app_path} at http://{resolved_host}:{resolved_port}")
    if reload:
        click.echo("Auto-reload enabled")

    uvicorn.run(
        app_path,
        host=resolved_host,
        port=resolved_port,
        reload=reload,
        app_dir=str(project_root),
    )

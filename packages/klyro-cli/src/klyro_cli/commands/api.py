from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import click

from klyro import Application
from klyro_api import OpenAPIConfig, OpenAPIGenerator
from klyro_cli.loader import ApplicationLoadError, load_application

DEFAULT_APP = "bootstrap.app:app"

__all__ = ["api_docs_command"]


def _load_app() -> Application:
    try:
        return load_application(DEFAULT_APP, Path.cwd())
    except ApplicationLoadError as exc:
        raise click.ClickException(str(exc)) from exc


@click.command("api:docs")
@click.option("--title", default="Klyro API", help="OpenAPI info.title.")
@click.option("--version", "api_version", default="1.0.0", help="OpenAPI info.version.")
@click.option("--output", type=click.Path(dir_okay=False, path_type=Path), default=None)
@click.option(
    "--prefix", "prefixes", multiple=True, default=("/api",), help="Included path prefix."
)
def api_docs_command(
    title: str,
    api_version: str,
    output: Path | None,
    prefixes: tuple[str, ...],
) -> None:
    """Generate an OpenAPI 3.1 document from the loaded application."""
    app = _load_app()
    config = OpenAPIConfig(
        title=title,
        version=api_version,
        include_prefixes=tuple(prefixes) or ("/api",),
    )
    try:
        document: dict[str, Any] = OpenAPIGenerator(app, config).document()
    except Exception as exc:
        raise click.ClickException(
            f"OpenAPI generation failed: {type(exc).__name__}: {exc}"
        ) from exc
    rendered = json.dumps(document, indent=2, sort_keys=True) + "\n"
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered, encoding="utf-8")
        click.echo(f"Wrote OpenAPI document to {output}.")
        return
    click.echo(rendered, nl=False)

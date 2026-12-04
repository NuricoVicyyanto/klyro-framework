from __future__ import annotations

from pathlib import Path

import click

from klyro_cli.project import ProjectGenerationError, create_project


@click.command("new")
@click.argument("name")
@click.option(
    "--path",
    "destination",
    type=click.Path(path_type=Path, file_okay=False, dir_okay=True),
    default=None,
    help="Destination directory. Defaults to ./NAME.",
)
def new_command(name: str, destination: Path | None) -> None:
    """Create a new Klyro application."""
    try:
        target = create_project(name, directory=destination)
    except ProjectGenerationError as exc:
        raise click.ClickException(str(exc)) from exc

    click.echo(f"Created Klyro application: {target}")
    click.echo("")
    click.echo("Next steps:")
    click.echo(f'  cd "{target}"')
    click.echo("  uv sync")
    click.echo("  uv run klyro serve")

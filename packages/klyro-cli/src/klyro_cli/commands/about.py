from __future__ import annotations

import platform
import sys

import click

from klyro import __version__


@click.command("about")
def about_command() -> None:
    """Show framework and runtime information."""
    click.echo(f"Klyro {__version__}")
    click.echo(f"Python {platform.python_version()} ({sys.platform})")
    click.echo(f"Platform {platform.system()} {platform.release()}")
    click.echo(
        "Controllers, service providers, configuration, database ORM, generators, "
        "and an ASGI kernel"
    )

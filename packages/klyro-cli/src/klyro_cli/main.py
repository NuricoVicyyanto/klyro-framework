from __future__ import annotations

import click

from klyro import __version__
from klyro_cli.commands import create_default_registry
from klyro_cli.registry import CommandRegistry

__all__ = ["build_cli", "cli", "main"]


def build_cli(registry: CommandRegistry | None = None) -> click.Group:
    """Build a fresh CLI group, optionally with a custom command registry."""

    @click.group(name="klyro", context_settings={"help_option_names": ["-h", "--help"]})
    @click.version_option(
        __version__,
        "-V",
        "--version",
        prog_name="Klyro",
        message="Klyro %(version)s",
    )
    def group() -> None:
        """Klyro framework command line."""

    (registry if registry is not None else create_default_registry()).install(group)
    return group


cli = build_cli()


def main() -> None:
    """Console script entry point."""
    cli()


if __name__ == "__main__":
    main()

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

import click

__all__ = ["CommandRegistrationError", "CommandRegistry"]


class CommandRegistrationError(ValueError):
    """Raised for invalid or duplicate command registration."""


class CommandRegistry:
    """An ordered, duplicate-safe collection of Click commands.

    Registries are instance-local. Build a fresh CLI with
    :func:`klyro_cli.main.build_cli` to extend or test commands without touching
    the default entry point.
    """

    __slots__ = ("_commands",)

    def __init__(self, commands: Iterable[click.Command] | None = None) -> None:
        self._commands: dict[str, click.Command] = {}
        for command in commands or ():
            self.register(command)

    def register(self, command: click.Command) -> None:
        """Register a command, rejecting missing and duplicate names."""
        if not isinstance(command, click.Command):
            raise CommandRegistrationError("Only Click commands can be registered")
        name = command.name
        if not name:
            raise CommandRegistrationError("Commands must have a non-empty name")
        if name in self._commands:
            raise CommandRegistrationError(f"Command already registered: {name!r}")
        self._commands[name] = command

    def register_many(self, commands: Iterable[click.Command]) -> None:
        """Register several commands in order."""
        for command in commands:
            self.register(command)

    def get(self, name: str) -> click.Command | None:
        """Return a command by name, or ``None``."""
        return self._commands.get(name)

    @property
    def commands(self) -> tuple[click.Command, ...]:
        """Registered commands in registration order."""
        return tuple(self._commands.values())

    @property
    def names(self) -> tuple[str, ...]:
        """Registered command names in registration order."""
        return tuple(self._commands)

    def install(self, group: click.Group) -> None:
        """Install every registered command into a Click group."""
        for command in self._commands.values():
            group.add_command(command)

    def __contains__(self, name: Any) -> bool:
        return isinstance(name, str) and name in self._commands

    def __len__(self) -> int:
        return len(self._commands)

    def __iter__(self) -> Iterator[click.Command]:
        return iter(self._commands.values())

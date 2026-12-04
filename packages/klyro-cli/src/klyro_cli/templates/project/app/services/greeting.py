from __future__ import annotations

from klyro import Config, Service


class GreetingService(Service):
    """Builds greeting messages from application configuration."""

    def __init__(self, config: Config) -> None:
        self.name = config.get_str("app.name")

    def message(self) -> str:
        """Return the greeting message."""
        return f"Hello from {self.name}!"

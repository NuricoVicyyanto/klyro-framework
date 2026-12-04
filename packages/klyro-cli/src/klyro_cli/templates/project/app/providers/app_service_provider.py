from __future__ import annotations

from klyro import ServiceProvider

from app.services.greeting import GreetingService


class AppServiceProvider(ServiceProvider):
    """Register the application's services."""

    def register(self) -> None:
        """Bind services into the application container."""
        self.app.register_service(GreetingService)

    def boot(self) -> None:
        """Run after every provider has registered."""

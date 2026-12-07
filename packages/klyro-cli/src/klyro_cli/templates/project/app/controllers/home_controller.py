from __future__ import annotations

import platform
from datetime import date

from klyro import Config, Controller, JSONResponse, Request, Response, __version__
from klyro_database import DatabaseManager
from klyro_infrastructure import HealthRegistry
from klyro_view import ViewEngine

from app.services.greeting import GreetingService


class HomeController(Controller):
    """Example controller with constructor, request, service, and view injection."""

    def __init__(
        self,
        greeting: GreetingService,
        config: Config,
        database: DatabaseManager,
        views: ViewEngine,
        health_registry: HealthRegistry,
    ) -> None:
        self.greeting = greeting
        self.config = config
        self.database = database
        self.views = views
        self.health_registry = health_registry
        self.environment = config.get_str("app.env", "development")

    async def index(self, request: Request) -> Response:
        """Render the default single-page landing screen."""
        return self.views.render(
            "pages/home.html",
            {
                "app_name": self.greeting.name,
                "app_message": self.greeting.message(),
                "environment": self.environment,
                "request_id": str(request.state.get("request_id", "unknown")),
                "klyro_version": __version__,
                "python_version": platform.python_version(),
                "database_driver": self.database.config.default_connection.driver.value,
                "year": str(date.today().year),
            },
            request=request,
        )

    async def api(self, request: Request) -> JSONResponse:
        """Return the application info JSON endpoint."""
        return self.json(
            {
                "name": self.greeting.name,
                "message": self.greeting.message(),
                "environment": self.environment,
                "request_id": str(request.state.get("request_id", "")),
                "version": __version__,
                "database": {
                    "connection": self.database.config.default,
                    "driver": self.database.config.default_connection.driver.value,
                },
            }
        )

    async def health(self) -> JSONResponse:
        """Check the default database connection."""
        result = await self.database.health_check()
        healthy = result.healthy
        return self.json(
            {
                "status": "ok" if healthy else "degraded",
                "database": {
                    "connection": result.connection,
                    "driver": result.driver.value,
                    "healthy": healthy,
                },
            },
            status_code=200 if healthy else 503,
        )

    async def readiness(self) -> JSONResponse:
        """Report readiness across registered infrastructure checks."""
        report = await self.health_registry.check()
        return self.json(
            {
                "status": "ready" if report.ready else "not_ready",
                "checks": [
                    {
                        "name": result.name,
                        "healthy": result.healthy,
                        "critical": result.critical,
                        "error": result.error,
                    }
                    for result in report.results
                ],
            },
            status_code=200 if report.ready else 503,
        )

    async def liveness(self) -> JSONResponse:
        """Report that the application process is alive."""
        return self.json({"status": "alive"})

    async def echo(self, request: Request) -> JSONResponse:
        """Echo a JSON request body."""
        return self.json({"received": request.json()})

    async def greet(self, name: str) -> JSONResponse:
        """Greet a named path parameter."""
        return self.json({"message": f"Hello, {name}!", "application": self.greeting.name})

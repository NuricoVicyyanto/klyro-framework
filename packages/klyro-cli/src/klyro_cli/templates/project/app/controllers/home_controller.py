from __future__ import annotations

import html
import platform
from datetime import date
from pathlib import Path

from klyro import Config, Controller, JSONResponse, Request, Response, __version__
from klyro_database import DatabaseManager

from app.services.greeting import GreetingService

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_WELCOME_PAGE = _PROJECT_ROOT / "resources" / "views" / "welcome.html"


class HomeController(Controller):
    """Example controller with constructor, request, and service injection."""

    def __init__(
        self,
        greeting: GreetingService,
        config: Config,
        database: DatabaseManager,
    ) -> None:
        self.greeting = greeting
        self.config = config
        self.database = database
        self.environment = config.get_str("app.env", "development")
        self._page = _WELCOME_PAGE.read_text(encoding="utf-8")

    async def index(self, request: Request) -> Response:
        """Render the default developer landing page."""
        request_id = str(request.state.get("request_id", "unknown"))
        page = self._page
        replacements = {
            "{{APP_NAME}}": self.greeting.name,
            "{{APP_MESSAGE}}": self.greeting.message(),
            "{{ENVIRONMENT}}": self.environment,
            "{{REQUEST_ID}}": request_id,
            "{{KLYRO_VERSION}}": __version__,
            "{{PYTHON_VERSION}}": platform.python_version(),
            "{{DATABASE_CONNECTION}}": self.database.config.default,
            "{{DATABASE_DRIVER}}": self.database.config.default_connection.driver.value,
            "{{YEAR}}": str(date.today().year),
        }
        for placeholder, value in replacements.items():
            page = page.replace(placeholder, html.escape(value))
        return Response(page, media_type="text/html; charset=utf-8")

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

    async def echo(self, request: Request) -> JSONResponse:
        """Echo a JSON request body."""
        return self.json({"received": request.json()})

    async def greet(self, name: str) -> JSONResponse:
        """Greet a named path parameter."""
        return self.json({"message": f"Hello, {name}!", "application": self.greeting.name})

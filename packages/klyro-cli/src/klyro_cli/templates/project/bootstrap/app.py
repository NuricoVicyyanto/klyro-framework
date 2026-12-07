from __future__ import annotations

from pathlib import Path

from klyro import Application, ConfigurationLoader, Environment, HTTPException, discover_providers
from klyro_database import DatabaseServiceProvider
from klyro_infrastructure import InfrastructureServiceProvider, ScheduleRegistry
from klyro_view import ErrorPages, ViewEngine, ViewServiceProvider

from app.schedules import register_schedules
from routes.web import register_routes

BASE_DIR = Path(__file__).resolve().parent.parent

environment = Environment(env_file=BASE_DIR / ".env")
environment.apply_to_environ()

config = ConfigurationLoader(
    BASE_DIR / "config",
    environment=environment,
    required={
        "app.name": str,
        "server.host": str,
        "server.port": str,
    },
).load()


def create_app() -> Application:
    """Build the application providers, middleware, routes, and error pages."""
    application = Application(config=config, environment=environment)
    application.register_providers(
        DatabaseServiceProvider,
        *discover_providers("app.providers"),
        InfrastructureServiceProvider,
        ViewServiceProvider,
    )
    register_schedules(application.container.resolve(ScheduleRegistry))
    register_routes(application)
    error_pages = ErrorPages(
        application.container.resolve(ViewEngine),
        debug=application.debug,
    )
    application.add_exception_handler(HTTPException, error_pages.handle_http)
    application.add_exception_handler(Exception, error_pages.handle_exception)
    return application


app = create_app()

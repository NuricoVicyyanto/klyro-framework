from __future__ import annotations

from pathlib import Path

from klyro import Application, ConfigurationLoader, Environment, discover_providers
from klyro_database import DatabaseServiceProvider
from klyro_infrastructure import InfrastructureServiceProvider, ScheduleRegistry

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
    """Build the application providers, middleware, and routes."""
    application = Application(config=config, environment=environment)
    application.register_providers(
        DatabaseServiceProvider,
        *discover_providers("app.providers"),
        InfrastructureServiceProvider,
    )
    register_schedules(application.container.resolve(ScheduleRegistry))
    register_routes(application)
    return application


app = create_app()

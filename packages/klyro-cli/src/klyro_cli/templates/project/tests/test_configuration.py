from __future__ import annotations

from klyro_database import DatabaseManager
from klyro_infrastructure import (
    CacheManager,
    HealthRegistry,
    Metrics,
    QueueManager,
    ScheduleRegistry,
    StorageManager,
)
from klyro_view import AssetManager, ViewEngine

from app.providers.app_service_provider import AppServiceProvider
from app.services.greeting import GreetingService
from bootstrap.app import app


def test_configuration_namespaces_are_loaded() -> None:
    app_config = app.config.namespace("app")

    assert app_config.get_str("name") == app.config.get_str("app.name")
    assert app.config.get_str("server.host")
    assert app.config.get_int("server.port") > 0
    assert app.config.get_str("logging.level")
    assert app.config.get_str("cache.default")
    assert app.config.get_str("vite.dev_server")


def test_environment_profile_is_available() -> None:
    assert app.environment is not None
    assert app.environment.profile.value in {"development", "testing", "production"}


def test_providers_register_services() -> None:
    assert any(isinstance(provider, AppServiceProvider) for provider in app.providers)

    service = app.container.resolve(GreetingService)
    assert service.message() == f"Hello from {app.config.get_str('app.name')}!"


def test_database_manager_is_registered() -> None:
    manager = app.container.resolve(DatabaseManager)
    assert manager.config.default == "default"
    assert "default" in manager.config.connections


def test_infrastructure_services_are_registered() -> None:
    assert isinstance(app.container.resolve(CacheManager), CacheManager)
    assert isinstance(app.container.resolve(QueueManager), QueueManager)
    assert isinstance(app.container.resolve(StorageManager), StorageManager)
    assert isinstance(app.container.resolve(ScheduleRegistry), ScheduleRegistry)
    assert isinstance(app.container.resolve(Metrics), Metrics)
    assert isinstance(app.container.resolve(HealthRegistry), HealthRegistry)
    assert isinstance(app.container.resolve(ViewEngine), ViewEngine)
    assert isinstance(app.container.resolve(AssetManager), AssetManager)

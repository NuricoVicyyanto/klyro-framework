from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx

from klyro import Application, Config
from klyro_cli.loader import load_application


async def call(
    app: Application,
    method: str,
    path: str,
    **kwargs: Any,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        return await client.request(method, path, **kwargs)


async def test_generated_home_route_returns_landing_page(application: Application) -> None:
    response = await call(application, "GET", "/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<!doctype html>" in response.text.lower()
    assert "hello-world" in response.text
    assert "Your application is" in response.text
    assert response.headers["x-request-id"]


async def test_generated_api_returns_json(application: Application) -> None:
    response = await call(application, "GET", "/api")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    body = response.json()
    assert body["name"] == "hello-world"
    assert body["message"] == "Hello from hello-world!"
    assert response.headers["x-request-id"] == body["request_id"]


async def test_generated_middleware_controller_and_echo_route(
    application: Application,
) -> None:
    response = await call(
        application,
        "GET",
        "/api",
        headers={"X-Request-ID": "acceptance-request"},
    )
    echo = await call(application, "POST", "/echo", json={"hello": "world"})
    greeting = await call(application, "GET", "/hello/Ada")

    assert response.headers["x-request-id"] == "acceptance-request"
    assert response.json()["request_id"] == "acceptance-request"
    assert echo.status_code == 200
    assert echo.json() == {"received": {"hello": "world"}}
    assert greeting.json() == {"message": "Hello, Ada!", "application": "hello-world"}


async def test_generated_error_responses(application: Application) -> None:
    missing = await call(application, "GET", "/missing")
    wrong_method = await call(application, "POST", "/")

    assert missing.status_code == 404
    assert missing.json() == {"detail": "Not Found"}
    assert wrong_method.status_code == 405
    assert wrong_method.headers["allow"] == "GET"


async def test_developers_can_register_additional_routes(application: Application) -> None:
    @application.get("/custom-health")
    async def custom_health() -> dict[str, str]:
        return {"status": "ok"}

    @application.post("/items")
    async def create_item() -> dict[str, bool]:
        return {"created": True}

    health_response = await call(application, "GET", "/custom-health")
    create_response = await call(application, "POST", "/items")

    assert health_response.json() == {"status": "ok"}
    assert create_response.json() == {"created": True}


async def test_generated_dependency_container_resolves_services(
    application: Application,
) -> None:
    assert application.container.resolve(Config) is application.config
    assert application.container.has(Config)

    from app.services.greeting import GreetingService

    service = application.container.resolve(GreetingService)
    assert service.message() == "Hello from hello-world!"


def test_generated_project_tests_pass(generated_project: Path) -> None:
    console_pytest = shutil.which("pytest", path=str(Path(sys.executable).parent))
    command = (
        [console_pytest, "-q"]
        if console_pytest is not None
        else [sys.executable, "-m", "pytest", "-q"]
    )
    result = subprocess.run(
        command,
        cwd=generated_project,
        capture_output=True,
        text=True,
        timeout=180,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "passed" in result.stdout


def test_generated_project_passes_ruff_and_mypy(generated_project: Path) -> None:
    commands = [
        [sys.executable, "-m", "ruff", "check", "."],
        [sys.executable, "-m", "ruff", "format", "--check", "."],
        [sys.executable, "-m", "mypy"],
    ]
    for command in commands:
        result = subprocess.run(
            command,
            cwd=generated_project,
            capture_output=True,
            text=True,
            timeout=180,
        )
        assert result.returncode == 0, f"{command}: {result.stdout}{result.stderr}"


def test_generated_project_can_be_loaded_by_the_loader(generated_project: Path) -> None:
    app = load_application("bootstrap.app:app", generated_project)

    assert isinstance(app, Application)
    assert app.config.get_str("app.name") == "hello-world"


def test_generated_project_structure(generated_project: Path) -> None:
    for relative in (
        "app/controllers",
        "app/exceptions",
        "app/middleware",
        "app/models",
        "app/providers",
        "app/services",
        "bootstrap",
        "config",
        "database",
        "resources",
        "routes",
        "storage",
        "tests",
    ):
        assert (generated_project / relative).is_dir(), relative
    for relative in (
        "pyproject.toml",
        ".env.example",
        "README.md",
        "config/app.py",
        "config/server.py",
        "config/database.py",
        "config/cache.py",
        "config/logging.py",
        "config/observability.py",
        "config/queue.py",
        "config/scheduler.py",
        "config/storage.py",
        "config/view.py",
        "config/assets.py",
        "config/vite.py",
        "app/schedules.py",
        "database/seeders/__init__.py",
        "resources/views/layouts/app.html",
        "resources/views/pages/home.html",
        "resources/views/components/badge.html",
        "resources/views/errors/404.html",
        "resources/views/errors/500.html",
        "resources/assets/css/app.css",
        "resources/assets/js/app.js",
        "resources/assets/images/klyro-logo.svg",
        "public/.gitkeep",
    ):
        assert (generated_project / relative).is_file(), relative


def test_generated_configuration_environment_and_providers(application: Application) -> None:
    assert application.config.get_str("app.name") == "hello-world"
    assert application.config.get_int("server.port") == 8000
    assert application.config.get_str("logging.level") == "INFO"
    assert application.config.get_str("cache.default") == "default"
    assert application.config.get_str("queue.driver") == "memory"
    assert application.environment is not None
    assert application.environment.is_development is True
    provider_names = {type(provider).__name__ for provider in application.providers}
    assert provider_names == {
        "AppServiceProvider",
        "DatabaseServiceProvider",
        "InfrastructureServiceProvider",
        "ViewServiceProvider",
    }


async def test_generated_static_asset_is_served(application: Application) -> None:
    response = await call(application, "GET", "/static/css/app.css")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/css")
    assert response.headers["cache-control"].startswith("public, max-age=")
    assert "--coral" in response.text

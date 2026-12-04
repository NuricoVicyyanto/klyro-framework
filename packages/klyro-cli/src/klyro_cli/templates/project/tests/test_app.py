from __future__ import annotations

from typing import Any

import httpx

from bootstrap.app import app


async def call(method: str, path: str, **kwargs: Any) -> httpx.Response:
    """Call the ASGI application without starting a network server."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        return await client.request(method, path, **kwargs)


async def test_home_returns_landing_page() -> None:
    response = await call("GET", "/")
    name = app.config.get_str("app.name")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<!doctype html>" in response.text.lower()
    assert name in response.text
    assert "Your application is" in response.text
    assert response.headers["x-request-id"]


async def test_api_returns_json_and_request_id() -> None:
    response = await call("GET", "/api")
    name = app.config.get_str("app.name")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json()["name"] == name
    assert response.json()["message"] == f"Hello from {name}!"
    assert response.json()["version"]
    assert response.headers["x-request-id"] == response.json()["request_id"]


async def test_health_checks_database() -> None:
    response = await call("GET", "/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["database"]["healthy"] is True


async def test_middleware_propagates_incoming_request_id() -> None:
    response = await call("GET", "/api", headers={"X-Request-ID": "test-request-id"})

    assert response.headers["x-request-id"] == "test-request-id"
    assert response.json()["request_id"] == "test-request-id"


async def test_controller_route_injects_path_parameters() -> None:
    response = await call("GET", "/hello/Ada")

    assert response.status_code == 200
    assert response.json() == {
        "message": "Hello, Ada!",
        "application": app.config.get_str("app.name"),
    }


async def test_post_route_echoes_json() -> None:
    response = await call("POST", "/echo", json={"hello": "world"})

    assert response.status_code == 200
    assert response.json() == {"received": {"hello": "world"}}


async def test_unknown_route_returns_404() -> None:
    response = await call("GET", "/does-not-exist")

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


async def test_wrong_method_returns_405() -> None:
    response = await call("POST", "/")

    assert response.status_code == 405
    assert response.headers["allow"] == "GET"

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from klyro import (
    Application,
    ApplicationError,
    Config,
    Container,
    Environment,
    HTTPException,
    JSONResponse,
    LifecycleError,
    Request,
    Response,
    TextResponse,
)


class GreetingService:
    def __init__(self, config: Config) -> None:
        self.name = config.get_str("app.name")

    def message(self) -> str:
        return f"Hello from {self.name}!"


class DomainError(Exception):
    pass


class ChildDomainError(DomainError):
    pass


class RecordingMiddleware:
    def __init__(self, name: str, events: list[str]) -> None:
        self.name = name
        self.events = events

    async def handle(self, request: Request, call_next: Any) -> Response:
        self.events.append(f"{self.name}:before")
        response = await call_next(request)
        self.events.append(f"{self.name}:after")
        return response


class ExceptionObservingMiddleware:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    async def handle(self, request: Request, call_next: Any) -> Response:
        try:
            return await call_next(request)
        except Exception:
            self.events.append("observed")
            raise


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "PATCH", "DELETE"])
async def test_all_route_methods_are_served(
    client_for: Callable[[Application], Any], method: str
) -> None:
    app = Application()

    async def handler() -> dict[str, str]:
        return {"method": method}

    getattr(app, method.lower())("/items", handler)

    async with client_for(app) as client:
        response = await client.request(method, "/items")

    assert response.status_code == 200
    assert response.json() == {"method": method}


async def test_json_text_scalar_and_empty_responses(
    client_for: Callable[[Application], Any],
) -> None:
    app = Application()

    app.get("/json", lambda: {"value": 1})
    app.get("/text", lambda: "plain")
    app.get("/number", lambda: 42)
    app.get("/none", lambda: None)
    app.get("/custom", lambda: TextResponse("custom", status_code=201))

    async with client_for(app) as client:
        json_response = await client.get("/json")
        text_response = await client.get("/text")
        number_response = await client.get("/number")
        empty_response = await client.get("/none")
        custom_response = await client.get("/custom")

    assert json_response.headers["content-type"] == "application/json"
    assert json_response.json() == {"value": 1}
    assert text_response.text == "plain"
    assert text_response.headers["content-type"].startswith("text/plain")
    assert number_response.json() == 42
    assert empty_response.status_code == 204
    assert empty_response.content == b""
    assert "content-length" not in empty_response.headers
    assert custom_response.status_code == 201
    assert custom_response.text == "custom"


async def test_404_and_405_responses(client_for: Callable[[Application], Any]) -> None:
    app = Application()

    @app.get("/users")
    async def users() -> dict[str, str]:
        return {}

    async with client_for(app) as client:
        not_found = await client.get("/missing")
        wrong_method = await client.delete("/users")

    assert not_found.status_code == 404
    assert not_found.json() == {"detail": "Not Found"}
    assert wrong_method.status_code == 405
    assert wrong_method.json() == {"detail": "Method Not Allowed"}
    assert wrong_method.headers["allow"] == "GET"


async def test_dynamic_path_parameters_and_dependency_injection(
    client_for: Callable[[Application], Any],
) -> None:
    app = Application(config={"app": {"name": "Klyro"}})
    app.container.singleton(GreetingService)

    @app.get("/greet/{name}")
    async def greet(request: Request, name: str, service: GreetingService) -> dict[str, Any]:
        return {
            "name": name,
            "message": service.message(),
            "path_params": dict(request.path_params),
        }

    async with client_for(app) as client:
        response = await client.get("/greet/Ada")

    assert response.status_code == 200
    assert response.json() == {
        "name": "Ada",
        "message": "Hello from Klyro!",
        "path_params": {"name": "Ada"},
    }


async def test_handler_defaults_and_sync_handlers(
    client_for: Callable[[Application], Any],
) -> None:
    app = Application()

    @app.get("/default")
    async def with_default(limit: int = 5) -> dict[str, int]:
        return {"limit": limit}

    @app.get("/thread")
    def sync_handler(request: Request) -> dict[str, bool]:
        return {"worker_thread": threading.current_thread() is not threading.main_thread()}

    async with client_for(app) as client:
        default_response = await client.get("/default")
        thread_response = await client.get("/thread")

    assert default_response.json() == {"limit": 5}
    assert thread_response.json() == {"worker_thread": True}


async def test_invalid_handler_signature_becomes_500(
    client_for: Callable[[Application], Any],
) -> None:
    app = Application(debug=True)

    @app.get("/broken")
    async def broken(value) -> dict[str, str]:  # type: ignore[no-untyped-def]
        return {"value": value}

    async with client_for(app) as client:
        response = await client.get("/broken")

    assert response.status_code == 500
    assert "Cannot inject parameter" in response.json()["detail"]


async def test_unsupported_handler_return_value_becomes_500(
    client_for: Callable[[Application], Any],
) -> None:
    app = Application(debug=True)
    app.get("/object", lambda: object())

    async with client_for(app) as client:
        response = await client.get("/object")

    assert response.status_code == 500
    assert "Unsupported response value" in response.json()["detail"]


async def test_http_exceptions_from_handlers_are_preserved(
    client_for: Callable[[Application], Any],
) -> None:
    app = Application()

    @app.get("/forbidden")
    async def forbidden() -> None:
        raise HTTPException(403, "Not allowed", headers={"X-Reason": "policy"})

    async with client_for(app) as client:
        response = await client.get("/forbidden")

    assert response.status_code == 403
    assert response.json() == {"detail": "Not allowed"}
    assert response.headers["x-reason"] == "policy"


async def test_unhandled_errors_are_hidden_without_debug(
    client_for: Callable[[Application], Any],
) -> None:
    app = Application()

    @app.get("/fail")
    async def fail() -> None:
        raise ValueError("secret")

    async with client_for(app) as client:
        response = await client.get("/fail")

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}


async def test_unhandled_errors_include_detail_in_debug(
    client_for: Callable[[Application], Any],
) -> None:
    app = Application(debug=True)

    @app.get("/fail")
    async def fail() -> None:
        raise ValueError("visible in debug")

    async with client_for(app) as client:
        response = await client.get("/fail")

    assert response.status_code == 500
    assert response.json() == {"detail": "ValueError: visible in debug"}


async def test_custom_exception_handlers_use_mro(
    client_for: Callable[[Application], Any],
) -> None:
    app = Application()

    @app.get("/domain")
    async def domain() -> None:
        raise ChildDomainError("child")

    def handle_domain(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"error": type(exc).__name__}, status_code=409)

    app.add_exception_handler(DomainError, handle_domain)

    async with client_for(app) as client:
        response = await client.get("/domain")

    assert response.status_code == 409
    assert response.json() == {"error": "ChildDomainError"}


async def test_failing_exception_handler_becomes_internal_error(
    client_for: Callable[[Application], Any],
) -> None:
    app = Application()

    @app.get("/domain")
    async def domain() -> None:
        raise DomainError("x")

    def broken_handler(request: Request, exc: Exception) -> Response:
        raise RuntimeError("handler failed")

    app.add_exception_handler(DomainError, broken_handler)

    async with client_for(app) as client:
        response = await client.get("/domain")

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}


async def test_middleware_runs_in_onion_order(
    client_for: Callable[[Application], Any],
) -> None:
    events: list[str] = []
    app = Application()
    app.add_middleware(RecordingMiddleware("outer", events))
    app.add_middleware(RecordingMiddleware("inner", events))

    @app.get("/")
    async def home() -> dict[str, str]:
        events.append("handler")
        return {"ok": "true"}

    async with client_for(app) as client:
        response = await client.get("/")

    assert response.json() == {"ok": "true"}
    assert events == ["outer:before", "inner:before", "handler", "inner:after", "outer:after"]


async def test_callable_middleware_can_modify_response_and_request_state(
    client_for: Callable[[Application], Any],
) -> None:
    async def add_header(request: Request, call_next: Callable[[Request], Any]) -> Response:
        request.state["marker"] = "seen"
        response = await call_next(request)
        response.headers.set("X-Middleware", request.state["marker"])
        return response

    app = Application()
    app.add_middleware(add_header)

    @app.get("/")
    async def home(request: Request) -> dict[str, str]:
        return {"marker": request.state["marker"]}

    async with client_for(app) as client:
        response = await client.get("/")

    assert response.headers["x-middleware"] == "seen"
    assert response.json() == {"marker": "seen"}


async def test_exceptions_propagate_through_middleware(
    client_for: Callable[[Application], Any],
) -> None:
    events: list[str] = []
    app = Application()
    app.add_middleware(ExceptionObservingMiddleware(events))

    @app.get("/")
    async def home() -> None:
        raise HTTPException(418, "teapot")

    async with client_for(app) as client:
        response = await client.get("/")

    assert events == ["observed"]
    assert response.status_code == 418
    assert response.json() == {"detail": "teapot"}


def test_invalid_middleware_and_exception_handler_types_are_rejected() -> None:
    app = Application()

    with pytest.raises(TypeError, match="Middleware"):
        app.add_middleware(object())  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="Exception subclass"):
        app.add_exception_handler(str, lambda request, exc: Response())  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="callable"):
        app.add_exception_handler(DomainError, "nope")  # type: ignore[arg-type]


async def test_lifecycle_hooks_run_once_and_in_order() -> None:
    events: list[str] = []
    app = Application()

    @app.on_startup
    async def start_one() -> None:
        events.append("start:one")

    @app.on_startup
    def start_two() -> None:
        events.append("start:two")

    @app.on_shutdown
    async def stop_one() -> None:
        events.append("stop:one")

    @app.on_shutdown
    def stop_two() -> None:
        events.append("stop:two")

    await app.start()
    await app.start()
    await app.shutdown()
    await app.shutdown()

    assert events == ["start:one", "start:two", "stop:two", "stop:one"]
    with pytest.raises(LifecycleError, match="cannot be restarted"):
        await app.start()


async def test_startup_failure_cleans_up_and_stops_application() -> None:
    events: list[str] = []
    app = Application()
    app.container.on_close(lambda: events.append("container:closed"))

    @app.on_startup
    async def start() -> None:
        events.append("started")

    @app.on_startup
    async def fail() -> None:
        raise RuntimeError("startup failed")

    @app.on_shutdown
    def shutdown() -> None:
        events.append("shutdown")

    with pytest.raises(RuntimeError, match="startup failed"):
        await app.start()

    assert events == ["started", "shutdown", "container:closed"]
    with pytest.raises(LifecycleError, match="cannot be restarted"):
        await app.start()


async def test_shutdown_attempts_every_hook_and_closes_container() -> None:
    events: list[str] = []
    app = Application()
    app.container.on_close(lambda: events.append("container"))

    @app.on_startup
    async def start() -> None:
        events.append("start")

    @app.on_shutdown
    async def fail() -> None:
        events.append("fail")
        raise RuntimeError("shutdown failed")

    @app.on_shutdown
    async def finish() -> None:
        events.append("finish")

    await app.start()

    with pytest.raises(RuntimeError, match="shutdown failed"):
        await app.shutdown()

    assert events == ["start", "finish", "fail", "container"]


async def test_shutdown_before_start_is_a_noop() -> None:
    app = Application()

    await app.shutdown()

    assert repr(app) == "Application(routes=0, debug=False, started=False, stopped=False)"


async def test_asgi_lifespan_protocol() -> None:
    events: list[str] = []
    app = Application()

    @app.on_startup
    async def start() -> None:
        events.append("start")

    @app.on_shutdown
    async def stop() -> None:
        events.append("stop")

    incoming = [{"type": "lifespan.startup"}, {"type": "lifespan.shutdown"}]
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        return incoming.pop(0)

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    await app({"type": "lifespan"}, receive, send)

    assert [message["type"] for message in sent] == [
        "lifespan.startup.complete",
        "lifespan.shutdown.complete",
    ]
    assert events == ["start", "stop"]


async def test_asgi_lifespan_reports_startup_failure() -> None:
    app = Application()

    @app.on_startup
    async def fail() -> None:
        raise RuntimeError("cannot start")

    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        return {"type": "lifespan.startup"}

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    await app({"type": "lifespan"}, receive, send)

    assert sent[0]["type"] == "lifespan.startup.failed"
    assert "cannot start" in sent[0]["message"]


async def test_asgi_lifespan_reports_shutdown_failure() -> None:
    app = Application()

    @app.on_shutdown
    async def fail() -> None:
        raise RuntimeError("cannot stop")

    sent: list[dict[str, Any]] = []
    incoming = [{"type": "lifespan.startup"}, {"type": "lifespan.shutdown"}]

    async def receive() -> dict[str, Any]:
        return incoming.pop(0)

    async def send(message: dict[str, Any]) -> None:
        sent.append(message)

    await app({"type": "lifespan"}, receive, send)

    assert sent[0]["type"] == "lifespan.startup.complete"
    assert sent[1]["type"] == "lifespan.shutdown.failed"
    assert "cannot stop" in sent[1]["message"]


async def test_unsupported_asgi_scope_type_is_rejected() -> None:
    app = Application()

    async def receive() -> dict[str, Any]:
        return {}

    async def send(message: dict[str, Any]) -> None:
        pass

    with pytest.raises(RuntimeError, match="Unsupported ASGI scope"):
        await app({"type": "websocket"}, receive, send)


async def test_lifespan_context_manager(client_for: Callable[[Application], Any]) -> None:
    app = Application()

    async def home() -> dict[str, bool]:
        return {"ok": True}

    app.get("/", home)

    async with app.lifespan(), client_for(app) as client:
        response = await client.get("/")

    assert response.json() == {"ok": True}


async def test_head_requests_have_no_body(client_for: Callable[[Application], Any]) -> None:
    app = Application()
    app.get("/", lambda: {"ok": True})

    async with client_for(app) as client:
        response = await client.head("/")

    assert response.status_code == 405
    assert response.content == b""


async def test_applications_are_independent() -> None:
    first = Application(config={"app": {"name": "first"}})
    second = Application(config={"app": {"name": "second"}})

    first.get("/first", lambda: {})

    assert first.container is not second.container
    assert first.config is not second.config
    assert first.config.get_str("app.name") == "first"
    assert len(first.router) == 1
    assert len(second.router) == 0


def test_container_instances_can_be_supplied() -> None:
    container = Container()
    container.instance("marker", "value")
    app = Application(container=container)

    assert app.container is container
    assert app.container.resolve("marker") == "value"


def test_debug_can_be_overridden() -> None:
    assert Application(config={"app": {"debug": False}}, debug=True).debug is True
    assert Application(config={"app": {"debug": True}}, debug=False).debug is False


async def test_handle_request_is_public_and_returns_responses() -> None:
    app = Application()

    @app.get("/")
    async def home() -> dict[str, str]:
        return {"ok": "yes"}

    success = await app.handle_request(Request(method="GET", path="/"))
    not_found = await app.handle_request(Request(method="GET", path="/missing"))

    assert success.status_code == 200
    assert success.body == b'{"ok":"yes"}'
    assert not_found.status_code == 404
    assert not_found.body == b'{"detail":"Not Found"}'


async def test_route_decorators_return_the_original_handler(
    client_for: Callable[[Application], Any],
) -> None:
    app = Application()

    async def home() -> dict[str, bool]:
        return {"ok": True}

    decorated = app.get("/")(home)
    registered = app.post("/other", home)

    assert decorated is home
    assert registered is home
    async with client_for(app) as client:
        response = await client.get("/")

    assert response.json() == {"ok": True}


class ApplicationDomainError(ApplicationError):
    pass


async def test_production_environment_forces_safe_debug(
    client_for: Callable[[Application], Any],
) -> None:
    environment = Environment(profile="production", env_file=Path("missing.env"), environ={})
    app = Application(config={"app": {"debug": True}}, debug=True, environment=environment)

    @app.get("/fail")
    async def fail() -> None:
        raise ValueError("must not leak")

    async with client_for(app) as client:
        response = await client.get("/fail")

    assert app.debug is False
    assert app.environment is environment
    assert app.container.resolve(Environment) is environment
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}
    assert "must not leak" not in response.text


async def test_development_environment_allows_configured_debug(
    client_for: Callable[[Application], Any],
) -> None:
    environment = Environment(profile="development", env_file=Path("missing.env"), environ={})
    app = Application(config={"app": {"debug": True}}, environment=environment)

    @app.get("/fail")
    async def fail() -> None:
        raise ValueError("visible")

    async with client_for(app) as client:
        response = await client.get("/fail")

    assert app.debug is True
    assert response.json() == {"detail": "ValueError: visible"}


async def test_application_errors_can_have_custom_handlers(
    client_for: Callable[[Application], Any],
) -> None:
    app = Application()

    @app.get("/domain")
    async def domain() -> None:
        raise ApplicationDomainError("domain failure")

    app.add_exception_handler(
        ApplicationDomainError,
        lambda request, exc: JSONResponse({"error": "application"}, status_code=503),
    )

    async with client_for(app) as client:
        response = await client.get("/domain")

    assert response.status_code == 503
    assert response.json() == {"error": "application"}


def test_invalid_environment_type_is_rejected() -> None:
    with pytest.raises(TypeError, match="Environment"):
        Application(environment="production")  # type: ignore[arg-type]

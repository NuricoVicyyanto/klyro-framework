from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from klyro import (
    Application,
    Controller,
    ControllerError,
    JSONResponse,
    RedirectResponse,
    Request,
    Response,
    RouteConflictError,
)


class CounterService:
    def __init__(self) -> None:
        self.calls = 0

    def next(self) -> int:
        self.calls += 1
        return self.calls


class ItemController(Controller):
    def __init__(self, counter: CounterService) -> None:
        self.counter = counter

    async def index(self, request: Request) -> JSONResponse:
        return self.json(
            {"action": "index", "method": request.method, "calls": self.counter.next()}
        )

    async def show(self, request: Request, id: str) -> JSONResponse:
        return self.json({"action": "show", "id": id})

    async def store(self, request: Request) -> dict[str, str]:
        return {"action": "store", "method": request.method}

    async def update(self, request: Request, id: str) -> dict[str, str]:
        return {"action": "update", "id": id, "method": request.method}

    async def destroy(self, request: Request, id: str) -> Response:
        return self.no_content()

    async def greet(self, name: str) -> JSONResponse:
        return self.json({"message": f"Hello, {name}!"})

    async def numbered(self, item_id: int) -> dict[str, int]:
        return {"item_id": item_id}


class IndexOnlyController(Controller):
    async def index(self) -> JSONResponse:
        return self.json({"index": True})


def test_controller_response_helpers() -> None:
    controller = Controller()

    json_response = controller.json({"ok": True}, status_code=201, headers={"X-Test": "yes"})
    text_response = controller.text("plain", status_code=202)
    empty_response = controller.no_content()
    redirect_response = controller.redirect("/target", status_code=307)

    assert json_response.status_code == 201
    assert json_response.headers["X-Test"] == "yes"
    assert json_response.body == b'{"ok":true}'
    assert text_response.status_code == 202
    assert text_response.body == b"plain"
    assert empty_response.status_code == 204
    assert isinstance(redirect_response, RedirectResponse)
    assert redirect_response.status_code == 307
    assert redirect_response.headers["Location"] == "/target"
    assert redirect_response.body == b""


def test_redirect_response_validation() -> None:
    with pytest.raises(ValueError, match="between 300 and 399"):
        RedirectResponse("/target", status_code=200)
    with pytest.raises(ValueError, match="non-empty"):
        RedirectResponse("")


def test_conventional_controller_routes_are_registered() -> None:
    app = Application()

    instance = app.controller("items", ItemController)

    assert isinstance(instance, ItemController)
    assert [(route.method, route.path) for route in app.router.routes] == [
        ("GET", "/items"),
        ("GET", "/items/{id}"),
        ("POST", "/items"),
        ("PUT", "/items/{id}"),
        ("PATCH", "/items/{id}"),
        ("DELETE", "/items/{id}"),
    ]


async def test_controller_actions_receive_request_parameters_and_dependencies(
    client_for: Callable[[Application], Any],
) -> None:
    app = Application()
    app.controller("items", ItemController)

    async with client_for(app) as client:
        index = await client.get("/items")
        show = await client.get("/items/42")
        store = await client.post("/items")
        update = await client.patch("/items/42")
        destroy = await client.delete("/items/42")

    assert index.status_code == 200
    assert index.json() == {"action": "index", "method": "GET", "calls": 1}
    assert show.json() == {"action": "show", "id": "42"}
    assert store.json() == {"action": "store", "method": "POST"}
    assert update.json() == {"action": "update", "id": "42", "method": "PATCH"}
    assert destroy.status_code == 204


def test_only_and_exclude_filter_registration() -> None:
    app = Application()
    app.controller("items", ItemController, only=("index", "store"), exclude=("store",))

    assert [(route.method, route.path) for route in app.router.routes] == [("GET", "/items")]


def test_invalid_controller_selections_are_rejected() -> None:
    app = Application()

    with pytest.raises(ControllerError, match="Unknown controller actions"):
        app.controller("items", ItemController, only=("unknown",))
    with pytest.raises(ControllerError, match="Unknown controller actions"):
        app.controller("items", ItemController, exclude=("unknown",))
    with pytest.raises(ControllerError, match="no callable action"):
        app.controller("items", IndexOnlyController, only=("show",))
    with pytest.raises(ControllerError, match="Controller subclasses"):
        app.controller("items", object)  # type: ignore[arg-type]


def test_root_prefix_and_missing_actions_are_handled() -> None:
    app = Application()
    app.controller("/", IndexOnlyController)

    assert [(route.method, route.path) for route in app.router.routes] == [("GET", "/")]


def test_controller_instances_and_container_bindings_are_supported() -> None:
    app = Application()
    instance = ItemController(CounterService())
    app.container.singleton(ItemController, lambda: instance)

    resolved = app.controller("items", ItemController, only=("index",))

    assert resolved is instance
    assert len(app.router) == 1


def test_controller_action_registration_and_injection() -> None:
    app = Application()

    greet = app.controller_action("GET", "/hello/{name}", ItemController, "greet")
    numbered = app.controller_action("GET", "/numbers/{item_id:int}", ItemController, "numbered")

    assert greet.method == "GET"
    assert greet.path == "/hello/{name}"
    assert numbered.path == "/numbers/{item_id:int}"


async def test_custom_controller_actions_inject_path_values(
    client_for: Callable[[Application], Any],
) -> None:
    app = Application()
    app.controller_action("GET", "/hello/{name}", ItemController, "greet")
    app.controller_action("GET", "/numbers/{item_id:int}", ItemController, "numbered")

    async with client_for(app) as client:
        greeting = await client.get("/hello/Ada")
        numbered = await client.get("/numbers/7")

    assert greeting.json() == {"message": "Hello, Ada!"}
    assert numbered.json() == {"item_id": 7}


def test_missing_controller_action_is_rejected() -> None:
    app = Application()

    with pytest.raises(ControllerError, match="no callable action"):
        app.controller_action("GET", "/missing", ItemController, "missing")


def test_controller_conventions_can_conflict_with_explicit_routes() -> None:
    app = Application()
    app.controller("items", ItemController, only=("index",))

    with pytest.raises(RouteConflictError):
        app.controller_action("GET", "/items", ItemController, "index")

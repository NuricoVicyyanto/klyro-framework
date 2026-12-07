from __future__ import annotations

import pytest

from klyro import (
    MethodNotAllowedError,
    NotFoundError,
    RouteConflictError,
    RouteError,
    Router,
)


async def home() -> dict[str, str]:
    return {"message": "home"}


async def show_user() -> dict[str, str]:
    return {"message": "user"}


async def create_user() -> dict[str, str]:
    return {"message": "created"}


def test_all_http_methods_can_be_registered() -> None:
    router = Router()

    router.get("/items", home)
    router.post("/items", create_user)
    router.put("/items", home)
    router.patch("/items", home)
    router.delete("/items", home)

    methods = [route.method for route in router.routes]
    assert methods == ["GET", "POST", "PUT", "PATCH", "DELETE"]
    assert len(router) == 5
    assert list(router) == list(router.routes)


def test_dynamic_path_parameters_are_strings_by_default() -> None:
    router = Router()
    route = router.get("/users/{user_id}", show_user)

    match = router.match("GET", "/users/42")

    assert match.route is route
    assert match.path_params == {"user_id": "42"}


def test_integer_path_parameters_are_converted() -> None:
    router = Router()
    router.get("/users/{user_id:int}", show_user)

    match = router.match("get", "/users/42")

    assert match.path_params == {"user_id": 42}
    assert isinstance(match.path_params["user_id"], int)


def test_integer_converter_mismatch_is_not_found() -> None:
    router = Router()
    router.get("/users/{user_id:int}", show_user)

    with pytest.raises(NotFoundError):
        router.match("GET", "/users/not-an-int")


def test_unmatched_path_raises_not_found() -> None:
    router = Router()
    router.get("/users", home)

    with pytest.raises(NotFoundError) as raised:
        router.match("GET", "/missing")
    assert raised.value.status_code == 404


def test_wrong_method_raises_method_not_allowed_with_allowed_methods() -> None:
    router = Router()
    router.get("/users", home)
    router.post("/users", create_user)

    with pytest.raises(MethodNotAllowedError) as raised:
        router.match("DELETE", "/users")

    assert raised.value.status_code == 405
    assert raised.value.allowed_methods == ("GET", "POST")
    assert raised.value.headers["Allow"] == "GET, POST"


def test_trailing_slashes_are_normalized_for_registration_and_matching() -> None:
    router = Router()
    router.get("/users/", home)

    assert router.routes[0].path == "/users"
    assert router.match("GET", "/users/").route.path == "/users"
    assert router.match("GET", "/users").route.path == "/users"


def test_duplicate_routes_are_rejected_after_normalization() -> None:
    router = Router()
    router.get("/users", home)

    with pytest.raises(RouteConflictError, match="Duplicate route"):
        router.get("/users/", show_user)

    router.post("/users", create_user)
    assert len(router) == 2


def test_mixed_dynamic_and_static_routes_follow_registration_order() -> None:
    router = Router()
    dynamic = router.get("/users/{user_id}", show_user)
    static = router.get("/users/me", home)

    assert router.match("GET", "/users/me").route is dynamic
    assert router.match("GET", "/users/other").route is dynamic
    assert router.routes[1] is static


def test_static_shortcut_does_not_mask_dynamic_method_match() -> None:
    router = Router()
    router.get("/users/me", home)
    dynamic = router.post("/users/{user_id}", create_user)

    assert router.match("POST", "/users/me").route is dynamic
    with pytest.raises(MethodNotAllowedError):
        router.match("DELETE", "/users/me")


def test_route_path_parameters_can_appear_inside_segments() -> None:
    router = Router()
    router.get("/images/{name}.png", home)

    match = router.match("GET", "/images/logo.png")

    assert match.path_params == {"name": "logo"}


@pytest.mark.parametrize(
    ("path", "message"),
    [
        ("users", "start with"),
        ("", "non-empty"),
        ("/users?page=1", "query strings"),
        ("/users/{id", "Malformed"),
        ("/users/{id}/{id}", "Duplicate route parameter"),
        ("/users/{id:uuid}", "Unknown route converter"),
    ],
)
def test_invalid_route_paths_are_rejected(path: str, message: str) -> None:
    router = Router()

    with pytest.raises(RouteError, match=message):
        router.get(path, home)


def test_invalid_methods_and_handlers_are_rejected() -> None:
    router = Router()

    with pytest.raises(RouteError, match="Invalid HTTP method"):
        router.add("GET1", "/items", home)
    with pytest.raises(RouteError, match="must be callable"):
        router.get("/items", None)  # type: ignore[arg-type]


def test_router_normalizes_empty_and_relative_request_paths() -> None:
    router = Router()
    router.get("/", home)
    router.get("/users", home)

    assert router.match("GET", "").route.path == "/"
    assert router.match("GET", "users/").route.path == "/users"


def test_route_names_are_preserved() -> None:
    router = Router()

    route = router.get("/named", home, name="named-home")

    assert route.name == "named-home"
    assert router.routes[0].name == "named-home"

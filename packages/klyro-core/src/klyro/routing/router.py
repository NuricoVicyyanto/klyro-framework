from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any
from urllib.parse import quote

from klyro.exceptions import MethodNotAllowedError, NotFoundError, RouteConflictError, RouteError
from klyro.routing.route import Handler, Route, RouteMatch

__all__ = ["Router"]

_METHODS = ("get", "post", "put", "patch", "delete")
_PARAMETER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)(?::([A-Za-z_]+))?\}")


def _build_route_url(route: Route, params: dict[str, str | int]) -> str:
    used: set[str] = set()

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in params:
            raise RouteError(f"Missing route parameter {name!r} for {route.name!r}")
        used.add(name)
        value = params[name]
        if match.group(2) == "int":
            try:
                value = int(value)
            except (TypeError, ValueError) as exc:
                raise RouteError(
                    f"Route parameter {name!r} for {route.name!r} must be an integer"
                ) from exc
        return quote(str(value), safe="")

    path = _PARAMETER.sub(replace, route.path)
    extra = set(params) - used
    if extra:
        names = ", ".join(sorted(extra))
        raise RouteError(f"Unexpected route parameter(s) for {route.name!r}: {names}")
    return path


def _normalize_request_path(path: str) -> str:
    if not path:
        return "/"
    if "?" in path:
        path = path.split("?", 1)[0]
    if not path.startswith("/"):
        path = f"/{path}"
    if len(path) > 1:
        path = path.rstrip("/") or "/"
    return path


class Router:
    """An ordered collection of routes.

    Routes are matched in registration order. A route only matches when both
    path and method match; path matches under other methods produce a 405 with
    the permitted methods.
    """

    __slots__ = ("_routes", "_static", "_static_shortcuts")

    def __init__(self) -> None:
        self._routes: list[Route] = []
        self._static: dict[tuple[str, str], Route] = {}
        self._static_shortcuts: set[str] = set()

    @property
    def routes(self) -> tuple[Route, ...]:
        """All routes in registration order."""
        return tuple(self._routes)

    def add(
        self,
        method: str,
        path: str,
        handler: Handler,
        *,
        name: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Route:
        """Register a route and return it.

        Raises:
            RouteError: For invalid methods, paths, converters, or handlers.
            RouteConflictError: When the same method and normalized path exist.
        """
        route = Route(
            method=method,
            path=path,
            handler=handler,
            name=name,
            metadata=metadata,
        )
        for existing in self._routes:
            if existing.method == route.method and existing.path == route.path:
                raise RouteConflictError(
                    f"Duplicate route registration: {route.method} {route.path}"
                )
        if "{" not in route.path:
            safe_shortcut = not any(
                "{" in existing.path and existing.match_path(route.path) is not None
                for existing in self._routes
            )
            self._static[(route.method, route.path)] = route
            if safe_shortcut:
                self._static_shortcuts.add(route.path)
        self._routes.append(route)
        return route

    def get(self, path: str, handler: Handler, *, name: str | None = None) -> Route:
        """Register a GET route."""
        return self.add("GET", path, handler, name=name)

    def post(self, path: str, handler: Handler, *, name: str | None = None) -> Route:
        """Register a POST route."""
        return self.add("POST", path, handler, name=name)

    def put(self, path: str, handler: Handler, *, name: str | None = None) -> Route:
        """Register a PUT route."""
        return self.add("PUT", path, handler, name=name)

    def patch(self, path: str, handler: Handler, *, name: str | None = None) -> Route:
        """Register a PATCH route."""
        return self.add("PATCH", path, handler, name=name)

    def delete(self, path: str, handler: Handler, *, name: str | None = None) -> Route:
        """Register a DELETE route."""
        return self.add("DELETE", path, handler, name=name)

    def url_for(self, route_name: str, **params: str | int) -> str:
        """Build a URL for a named route, validating required parameters."""
        if not isinstance(route_name, str) or not route_name:
            raise RouteError("Route names must be non-empty strings")
        for route in self._routes:
            if route.name == route_name:
                return _build_route_url(route, params)
        raise RouteError(f"Unknown route name: {route_name!r}")

    def match(self, method: str, path: str) -> RouteMatch:
        """Match a request path and method.

        Raises:
            NotFoundError: When no route matches the path.
            MethodNotAllowedError: When the path matches under other methods.
        """
        normalized_method = method.upper()
        normalized_path = _normalize_request_path(path)
        if normalized_path in self._static_shortcuts:
            static_route = self._static.get((normalized_method, normalized_path))
            if static_route is not None:
                return RouteMatch(route=static_route, path_params={})
        allowed: list[str] = []

        for route in self._routes:
            path_params = route.match_path(normalized_path)
            if path_params is None:
                continue
            if route.method == normalized_method:
                return RouteMatch(route=route, path_params=path_params)
            allowed.append(route.method)

        if allowed:
            raise MethodNotAllowedError(allowed)
        raise NotFoundError()

    def __iter__(self) -> Iterator[Route]:
        return iter(self._routes)

    def __len__(self) -> int:
        return len(self._routes)

    def __repr__(self) -> str:
        return f"Router(routes={len(self._routes)})"

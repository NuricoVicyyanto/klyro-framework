from __future__ import annotations

from collections.abc import Iterator

from klyro.exceptions import MethodNotAllowedError, NotFoundError, RouteConflictError
from klyro.routing.route import Handler, Route, RouteMatch

__all__ = ["Router"]

_METHODS = ("get", "post", "put", "patch", "delete")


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

    __slots__ = ("_routes",)

    def __init__(self) -> None:
        self._routes: list[Route] = []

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
    ) -> Route:
        """Register a route and return it.

        Raises:
            RouteError: For invalid methods, paths, converters, or handlers.
            RouteConflictError: When the same method and normalized path exist.
        """
        route = Route(method=method, path=path, handler=handler, name=name)
        for existing in self._routes:
            if existing.method == route.method and existing.path == route.path:
                raise RouteConflictError(
                    f"Duplicate route registration: {route.method} {route.path}"
                )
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

    def match(self, method: str, path: str) -> RouteMatch:
        """Match a request path and method.

        Raises:
            NotFoundError: When no route matches the path.
            MethodNotAllowedError: When the path matches under other methods.
        """
        normalized_method = method.upper()
        normalized_path = _normalize_request_path(path)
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

from __future__ import annotations

from collections.abc import Iterable, Mapping
from http import HTTPStatus
from typing import Any

__all__ = [
    "ApplicationError",
    "CircularDependencyError",
    "ConfigurationError",
    "ContainerError",
    "ContainerResolutionError",
    "ControllerError",
    "HTTPException",
    "HandlerError",
    "KlyroError",
    "LifecycleError",
    "MethodNotAllowedError",
    "NotFoundError",
    "ProviderDependencyError",
    "ProviderError",
    "ProviderRegistrationError",
    "RouteConflictError",
    "RouteError",
]


class KlyroError(Exception):
    """Base class for all framework-specific errors."""


class ApplicationError(KlyroError):
    """Base class for application-level runtime and configuration failures."""


class ConfigurationError(KlyroError):
    """Raised when configuration is structurally invalid or mistyped."""


class LifecycleError(KlyroError):
    """Raised when an application lifecycle transition is invalid."""


class ContainerError(KlyroError):
    """Base class for dependency container failures."""


class ContainerResolutionError(ContainerError):
    """Raised when the container cannot resolve a registered or concrete type."""


class CircularDependencyError(ContainerError):
    """Raised when constructor dependencies form a cycle."""


class RouteError(KlyroError):
    """Base class for routing definition errors."""


class RouteConflictError(RouteError):
    """Raised when the same method and path are registered twice."""


class HandlerError(ApplicationError):
    """Raised when a route handler cannot be invoked or has an invalid result."""


class ControllerError(ApplicationError):
    """Raised for invalid controller registration or actions."""


class ProviderError(ApplicationError):
    """Base class for service provider failures."""


class ProviderRegistrationError(ProviderError):
    """Raised for duplicate or invalid provider registration."""


class ProviderDependencyError(ProviderError):
    """Raised when provider dependencies are missing or cyclic."""


class HTTPException(KlyroError):
    """An exception that maps directly to an HTTP error response.

    Args:
        status_code: Error status in the 400-599 range.
        detail: JSON-serializable error detail. Defaults to the standard HTTP
            reason phrase.
        headers: Optional response headers, such as ``Allow``.
    """

    def __init__(
        self,
        status_code: int | HTTPStatus,
        detail: Any = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        code = int(status_code)
        if not 400 <= code <= 599:
            raise ValueError("HTTPException status_code must be between 400 and 599")
        if detail is None:
            try:
                detail = HTTPStatus(code).phrase
            except ValueError:
                detail = "HTTP Error"
        self.status_code = code
        self.detail = detail
        self.headers: dict[str, str] = dict(headers or {})
        super().__init__(f"{code}: {detail}")


class NotFoundError(HTTPException):
    """A 404 response for an unmatched route."""

    def __init__(self, detail: Any = "Not Found") -> None:
        super().__init__(404, detail)


class MethodNotAllowedError(HTTPException):
    """A 405 response for a path that exists under other HTTP methods."""

    def __init__(self, allowed_methods: Iterable[str]) -> None:
        self.allowed_methods = tuple(sorted({method.upper() for method in allowed_methods}))
        super().__init__(
            405,
            "Method Not Allowed",
            headers={"Allow": ", ".join(self.allowed_methods)},
        )

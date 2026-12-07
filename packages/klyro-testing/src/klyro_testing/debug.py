from __future__ import annotations

import logging
import traceback
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from klyro import Application, NextHandler, Request, Response

__all__ = [
    "DebugMiddleware",
    "RouteInfo",
    "format_exception",
    "inspect_container",
    "inspect_middleware",
    "inspect_routes",
    "redact_headers",
    "redact_mapping",
    "safe_config",
    "snapshot_request",
]

REDACTED = "***REDACTED***"
_SENSITIVE = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "private_key",
    "credential",
    "authorization",
    "cookie",
    "session",
    "csrf",
)
_HEADERS = {"authorization", "cookie", "set-cookie", "x-api-key", "x-csrf-token"}

logger = logging.getLogger("klyro.testing.debug")


def _sensitive(name: object) -> bool:
    lowered = str(name).lower()
    return any(fragment in lowered for fragment in _SENSITIVE)


def _redact_url(value: str) -> str:
    if "://" not in value or "@" not in value:
        return value
    try:
        parts = urlsplit(value)
    except ValueError:
        return REDACTED
    if parts.password is None:
        return value
    host = parts.hostname or ""
    if parts.port:
        host = f"{host}:{parts.port}"
    netloc = f"{parts.username or ''}:{REDACTED}@{host}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def redact_mapping(value: Any, *, depth: int = 0) -> Any:
    """Recursively redact values under sensitive-looking keys and URL passwords."""
    if depth > 12:
        return REDACTED
    if isinstance(value, Mapping):
        redacted: dict[str, Any] = {}
        for key, item in value.items():
            text_key = str(key)
            if _sensitive(text_key):
                redacted[text_key] = REDACTED
            elif isinstance(item, str):
                redacted[text_key] = _redact_url(item)
            else:
                redacted[text_key] = redact_mapping(item, depth=depth + 1)
        return redacted
    if isinstance(value, (list, tuple, set, frozenset)):
        return [redact_mapping(item, depth=depth + 1) for item in value]
    if isinstance(value, str):
        return _redact_url(value)
    return value


def redact_headers(headers: Mapping[str, str]) -> dict[str, str]:
    return {
        key: REDACTED if key.lower() in _HEADERS or _sensitive(key) else value
        for key, value in headers.items()
    }


def safe_config(app: Application) -> dict[str, Any]:
    value = redact_mapping(app.config.redacted())
    return value if isinstance(value, dict) else {}


def snapshot_request(request: Request, *, redact: bool = True) -> dict[str, Any]:
    query = dict(request.query_params)
    headers = dict(request.headers)
    if redact:
        query = redact_mapping(query)
        headers = redact_headers(headers)
    return {
        "method": request.method,
        "path": request.path,
        "route": request.state.get("route_name"),
        "query": query,
        "headers": headers,
        "client": None if request.client is None else request.client[0],
        "content_length": len(request.body),
        "request_id": request.state.get("request_id"),
    }


@dataclass(frozen=True, slots=True)
class RouteInfo:
    method: str
    path: str
    name: str | None
    handler: str

    @property
    def display(self) -> str:
        return f"{self.method:<7} {self.path:<40} {self.name or '-'}"


def inspect_routes(app: Application) -> tuple[RouteInfo, ...]:
    return tuple(
        RouteInfo(
            method=route.method,
            path=route.path,
            name=route.name,
            handler=(
                f"{route.handler.__module__}."
                f"{getattr(route.handler, '__qualname__', type(route.handler).__name__)}"
            ),
        )
        for route in app.router.routes
    )


def inspect_middleware(app: Application) -> tuple[str, ...]:
    return tuple(
        f"{type(middleware).__module__}.{type(middleware).__qualname__}"
        for middleware in app.middleware
    )


def inspect_container(app: Application) -> tuple[str, ...]:
    return app.container.binding_keys


def format_exception(exc: BaseException, *, debug: bool = False) -> str:
    """Return detailed traceback text only when explicitly in debug mode."""
    if not debug:
        return "Internal Server Error"
    return "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))


class DebugMiddleware:
    """Development-only request diagnostics; disabled by default in production."""

    def __init__(self, *, enabled: bool = False) -> None:
        self.enabled = enabled

    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        if not self.enabled:
            return await call_next(request)
        snapshot = snapshot_request(request)
        request.state["debug_request"] = snapshot
        logger.debug("Request diagnostics: %s", snapshot)
        response = await call_next(request)
        response.headers.set("X-Debug-Mode", "1")
        return response

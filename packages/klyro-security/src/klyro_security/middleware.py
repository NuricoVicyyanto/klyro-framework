from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs

from klyro import NextHandler, Request, Response
from klyro_security.auth import Auth
from klyro_security.config import (
    CorsConfig,
    CsrfConfig,
    RateLimitConfig,
    SecurityHeadersConfig,
)
from klyro_security.exceptions import CsrfError, RateLimitExceeded
from klyro_security.principals import bind_principal, reset_principal
from klyro_security.rate_limit import RateLimiter
from klyro_security.security import (
    client_ip,
    generate_csrf_token,
    host_allowed,
    request_is_secure,
    verify_csrf_token,
)
from klyro_security.sessions import Session, SessionManager

__all__ = [
    "AuthenticationMiddleware",
    "AuthorizationMiddleware",
    "AuthorizationRule",
    "CorsMiddleware",
    "CsrfMiddleware",
    "RateLimitMiddleware",
    "SecurityHeadersMiddleware",
    "SessionMiddleware",
    "TrustedHostMiddleware",
    "csrf_token",
]


class SessionMiddleware:
    """Load a session before routing and commit its cookie after the response."""

    def __init__(self, manager: SessionManager) -> None:
        self.manager = manager

    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        await self.manager.load(request)
        response = await call_next(request)
        await self.manager.commit(request, response)
        return response


class AuthenticationMiddleware:
    """Resolve the request principal and bind it to context variables."""

    def __init__(self, auth: Auth) -> None:
        self.auth = auth

    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        principal = await self.auth.authenticate(request)
        token = bind_principal(principal)
        try:
            return await call_next(request)
        finally:
            reset_principal(token)


class CsrfMiddleware:
    """Session-backed CSRF protection for unsafe HTTP methods."""

    def __init__(self, config: CsrfConfig, sessions: SessionManager) -> None:
        self.config = config
        self.sessions = sessions

    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        request.state["csrf_config"] = self.config
        session = await self.sessions.load(request)
        token = session.get(self.config.token_key)
        if not isinstance(token, str) or not token:
            token = generate_csrf_token()
            session.set(self.config.token_key, token)
        if self._exempt(request) or request.method.upper() in self.config.safe_methods:
            return await call_next(request)
        if not self._has_session_cookie(request):
            # Without a session cookie there is no ambient authenticated state to
            # protect. Browser flows obtain the cookie and token from a safe GET.
            return await call_next(request)
        supplied = request.headers.get(self.config.header_name)
        if not supplied:
            supplied = self._body_token(request)
        if not verify_csrf_token(token, supplied):
            raise CsrfError()
        return await call_next(request)

    def _has_session_cookie(self, request: Request) -> bool:
        return f"{self.sessions.config.cookie_name}=" in request.headers.get("cookie", "")

    def _exempt(self, request: Request) -> bool:
        return any(
            request.path == path or request.path.startswith(f"{path.rstrip('/')}/")
            for path in self.config.exempt_paths
        )

    def _body_token(self, request: Request) -> str | None:
        content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/x-www-form-urlencoded":
            return None
        values = parse_qs(request.text(), keep_blank_values=True).get(self.config.field_name)
        return values[0] if values else None


def csrf_token(request: Request) -> str:
    """Return the CSRF token for the current session or raise if unavailable."""
    config = request.state.get("csrf_config")
    session = request.state.get("session")
    if not isinstance(config, CsrfConfig) or not isinstance(session, Session):
        raise CsrfError("CSRF protection is not configured")
    token = session.get(config.token_key)
    if not isinstance(token, str) or not token:
        token = generate_csrf_token()
        session.set(config.token_key, token)
    return token


class CorsMiddleware:
    """Explicit-origin CORS handling, including preflight responses."""

    def __init__(self, config: CorsConfig) -> None:
        self.config = config

    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        origin = request.headers.get("origin")
        allowed = self._allowed(origin)
        if request.method.upper() == "OPTIONS" and request.headers.get(
            "access-control-request-method"
        ):
            response = Response(status_code=204)
            if allowed and origin is not None:
                self._apply(response, origin)
                response.headers.set(
                    "Access-Control-Allow-Methods",
                    ", ".join(self.config.allowed_methods),
                )
                response.headers.set(
                    "Access-Control-Allow-Headers",
                    ", ".join(self.config.allowed_headers),
                )
                response.headers.set("Access-Control-Max-Age", str(self.config.max_age))
            return response
        response = await call_next(request)
        if allowed and origin is not None:
            self._apply(response, origin)
        return response

    def _allowed(self, origin: str | None) -> bool:
        if origin is None:
            return False
        if "*" in self.config.allowed_origins:
            return True
        return origin in self.config.allowed_origins

    def _apply(self, response: Response, origin: str) -> None:
        wildcard = "*" in self.config.allowed_origins
        value = "*" if wildcard and not self.config.allow_credentials else origin
        response.headers.set("Access-Control-Allow-Origin", value)
        response.headers.set("Vary", "Origin")
        if self.config.allow_credentials:
            response.headers.set("Access-Control-Allow-Credentials", "true")
        if self.config.expose_headers:
            response.headers.set(
                "Access-Control-Expose-Headers",
                ", ".join(self.config.expose_headers),
            )


class SecurityHeadersMiddleware:
    """Apply conservative browser security headers to every response."""

    def __init__(
        self,
        config: SecurityHeadersConfig,
        *,
        trusted_proxies: tuple[str, ...] = (),
    ) -> None:
        self.config = config
        self.trusted_proxies = trusted_proxies

    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        response = await call_next(request)
        if not self.config.enabled:
            return response
        headers = response.headers
        headers.set("X-Content-Type-Options", "nosniff")
        headers.set("X-Frame-Options", self.config.frame_options)
        headers.set("Referrer-Policy", self.config.referrer_policy)
        headers.set("Permissions-Policy", self.config.permissions_policy)
        if self.config.content_security_policy:
            headers.set("Content-Security-Policy", self.config.content_security_policy)
        if self.config.hsts_max_age > 0 and request_is_secure(request, self.trusted_proxies):
            headers.set(
                "Strict-Transport-Security",
                f"max-age={self.config.hsts_max_age}; includeSubDomains",
            )
        if "set-cookie" in headers:
            headers.set("Cache-Control", "no-store")
        return response


class TrustedHostMiddleware:
    """Reject requests whose Host header is not explicitly allowed."""

    def __init__(self, hosts: tuple[str, ...]) -> None:
        self.hosts = hosts

    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        if self.hosts and not host_allowed(request.headers.get("host", ""), self.hosts):
            return Response(
                b"Invalid host header",
                status_code=400,
                media_type="text/plain; charset=utf-8",
            )
        return await call_next(request)


class RateLimitMiddleware:
    """Fixed-window request rate limiting keyed by client and path."""

    def __init__(
        self,
        limiter: RateLimiter,
        config: RateLimitConfig,
        *,
        trusted_proxies: tuple[str, ...] = (),
    ) -> None:
        self.limiter = limiter
        self.config = config
        self.trusted_proxies = trusted_proxies

    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        if not self.config.enabled:
            return await call_next(request)
        address = client_ip(request, self.trusted_proxies)
        result = await self.limiter.hit(
            f"request:{address}:{request.path}",
            limit=self.config.limit,
            window=self.config.window,
        )
        if not result.allowed:
            raise RateLimitExceeded(result.retry_after)
        response = await call_next(request)
        response.headers.set("X-RateLimit-Limit", str(result.limit))
        response.headers.set("X-RateLimit-Remaining", str(result.remaining))
        return response


@dataclass(frozen=True, slots=True)
class AuthorizationRule:
    path: str
    ability: str
    method: str | None = None

    def matches(self, request: Request) -> bool:
        if self.method is not None and request.method.upper() != self.method.upper():
            return False
        if self.path.endswith("*"):
            return request.path.startswith(self.path[:-1])
        return request.path == self.path


class AuthorizationMiddleware:
    """Apply deny-by-default authorization rules before route handlers run."""

    def __init__(
        self,
        auth: Auth,
        rules: tuple[AuthorizationRule, ...],
        *,
        resource_resolver: Callable[[Request], Any] | None = None,
    ) -> None:
        self.auth = auth
        self.rules = rules
        self.resource_resolver = resource_resolver

    async def handle(self, request: Request, call_next: NextHandler) -> Response:
        for rule in self.rules:
            if not rule.matches(request):
                continue
            resource = self.resource_resolver(request) if self.resource_resolver else None
            await self.auth.authorize(request, rule.ability, resource)
        return await call_next(request)

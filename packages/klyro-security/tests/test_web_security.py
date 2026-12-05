from __future__ import annotations

import pytest

from klyro import Request, Response
from klyro_security import (
    AuthorizationMiddleware,
    AuthorizationRule,
    CorsConfig,
    CorsMiddleware,
    CsrfConfig,
    CsrfError,
    CsrfMiddleware,
    InMemoryRateLimiter,
    RateLimitConfig,
    RateLimitExceeded,
    RateLimitMiddleware,
    SecurityHeadersConfig,
    SecurityHeadersMiddleware,
    SessionConfig,
    SessionManager,
    SessionMiddleware,
    TrustedHostMiddleware,
    client_ip,
    csrf_token,
    host_allowed,
    is_safe_redirect,
    request_is_secure,
)
from klyro_security.sessions import InMemorySessionStore


async def _session_pair() -> tuple[SessionManager, SessionMiddleware]:
    sessions = SessionManager(SessionConfig(), InMemorySessionStore())
    return sessions, SessionMiddleware(sessions)


async def test_csrf_protection_and_token_generation() -> None:
    sessions, session_middleware = await _session_pair()
    csrf = CsrfMiddleware(CsrfConfig(), sessions)

    async def handler(request: Request) -> Response:
        return Response("ok")

    get_request = Request(method="GET")
    get_response = await session_middleware.handle(
        get_request,
        lambda request: csrf.handle(request, handler),
    )
    token = csrf_token(get_request)
    assert token
    assert "set-cookie" in get_response.headers

    cookie = get_response.headers["set-cookie"].split(";")[0]
    post_request = Request(method="POST", headers={"cookie": cookie})
    with pytest.raises(CsrfError):
        await session_middleware.handle(post_request, lambda request: csrf.handle(request, handler))

    accepted = Request(
        method="POST",
        headers={
            "cookie": get_response.headers["set-cookie"].split(";")[0],
            "x-csrf-token": token,
        },
    )
    response = await session_middleware.handle(
        accepted,
        lambda request: csrf.handle(request, handler),
    )
    assert response.body == b"ok"

    form = Request(
        method="POST",
        headers={
            "cookie": get_response.headers["set-cookie"].split(";")[0],
            "content-type": "application/x-www-form-urlencoded",
        },
        body=f"_csrf_token={token}".encode(),
    )
    response = await session_middleware.handle(
        form,
        lambda request: csrf.handle(request, handler),
    )
    assert response.status_code == 200

    exempt = CsrfMiddleware(CsrfConfig(exempt_paths=("/webhook",)), sessions)
    assert await exempt.handle(Request(method="POST", path="/webhook"), handler)


async def test_cors_explicit_origins_and_preflight() -> None:
    config = CorsConfig(
        allowed_origins=("https://app.example.com",),
        allow_credentials=True,
        expose_headers=("x-request-id",),
    )
    middleware = CorsMiddleware(config)

    async def handler(request: Request) -> Response:
        return Response("ok")

    response = await middleware.handle(
        Request(headers={"origin": "https://app.example.com"}),
        handler,
    )
    assert response.headers["access-control-allow-origin"] == "https://app.example.com"
    assert response.headers["access-control-allow-credentials"] == "true"
    assert response.headers["access-control-expose-headers"] == "x-request-id"

    blocked = await middleware.handle(
        Request(headers={"origin": "https://evil.example.com"}),
        handler,
    )
    assert "access-control-allow-origin" not in blocked.headers

    preflight = await middleware.handle(
        Request(
            method="OPTIONS",
            headers={
                "origin": "https://app.example.com",
                "access-control-request-method": "POST",
            },
        ),
        handler,
    )
    assert preflight.status_code == 204
    assert preflight.headers["access-control-allow-methods"]

    with pytest.raises(ValueError, match="wildcard"):
        CorsConfig(allowed_origins=("*",), allow_credentials=True)


async def test_rate_limit_middleware_and_reset() -> None:
    limiter = InMemoryRateLimiter()
    config = RateLimitConfig(limit=1, window=60)
    middleware = RateLimitMiddleware(limiter, config)

    async def handler(request: Request) -> Response:
        return Response("ok")

    response = await middleware.handle(
        Request(client=("203.0.113.10", 1234), path="/api"),
        handler,
    )
    assert response.headers["x-ratelimit-remaining"] == "0"
    with pytest.raises(RateLimitExceeded) as error:
        await middleware.handle(
            Request(client=("203.0.113.10", 1234), path="/api"),
            handler,
        )
    assert error.value.retry_after > 0
    await limiter.reset("request:203.0.113.10:/api")
    assert (
        await middleware.handle(
            Request(client=("203.0.113.10", 1234), path="/api"),
            handler,
        )
    ).status_code == 200


async def test_security_headers_trusted_hosts_and_proxy_utilities() -> None:
    headers = SecurityHeadersMiddleware(SecurityHeadersConfig())
    response = await headers.handle(
        Request(scheme="https"),
        _response_with_cookie,
    )
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["strict-transport-security"].startswith("max-age=")
    assert response.headers["cache-control"] == "no-store"

    hosts = TrustedHostMiddleware(("example.com", "*.example.org"))
    assert (await hosts.handle(Request(headers={"host": "example.com"}), _ok)).status_code == 200
    assert (
        await hosts.handle(Request(headers={"host": "evil.example.net"}), _ok)
    ).status_code == 400
    assert host_allowed("api.example.org:8443", ("*.example.org",))
    assert not host_allowed("example.org.evil", ("*.example.org",))

    request = Request(
        client=("10.0.0.5", 1),
        headers={"x-forwarded-for": "198.51.100.7", "x-forwarded-proto": "https"},
    )
    assert client_ip(request, ("10.0.0.0/8",)) == "198.51.100.7"
    assert request_is_secure(request, ("10.0.0.0/8",)) is True
    assert client_ip(Request(client=("198.51.100.7", 1)), ()) == "198.51.100.7"


async def test_safe_redirect_validation() -> None:
    assert is_safe_redirect("/dashboard")
    assert is_safe_redirect("https://app.example.com/path", allowed_hosts=("app.example.com",))
    assert not is_safe_redirect("//evil.example.com")
    assert not is_safe_redirect("javascript:alert(1)")
    assert not is_safe_redirect("https://evil.example.com", allowed_hosts=("app.example.com",))
    assert not is_safe_redirect(
        "http://app.example.com", allowed_hosts=("app.example.com",), require_https=True
    )
    assert not is_safe_redirect("/\\evil")


async def test_authorization_middleware_blocks_before_handler() -> None:
    called = False

    class FakeAuth:
        async def authorize(self, request: Request, ability: str, resource: object = None) -> None:
            raise PermissionError("denied")

    middleware = AuthorizationMiddleware(
        FakeAuth(),  # type: ignore[arg-type]
        (AuthorizationRule(path="/admin/*", ability="admin.access"),),
    )

    async def handler(request: Request) -> Response:
        nonlocal called
        called = True
        return Response("ok")

    with pytest.raises(PermissionError):
        await middleware.handle(Request(method="GET", path="/admin/users"), handler)
    assert called is False
    assert (
        await middleware.handle(Request(method="GET", path="/public"), handler)
    ).status_code == 200
    assert called is True


async def _ok(request: Request) -> Response:
    return Response("ok")


async def _response_with_cookie(request: Request) -> Response:
    response = Response("ok")
    response.headers.set("Set-Cookie", "session=abc")
    return response

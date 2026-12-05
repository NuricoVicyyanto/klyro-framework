from __future__ import annotations

import asyncio
from dataclasses import dataclass

import pytest

from klyro import Request, Response
from klyro_infrastructure import EventDispatcher
from klyro_security import (
    Argon2PasswordHasher,
    Auth,
    AuthenticationFailed,
    AuthenticationSucceeded,
    AuthManager,
    AuthorizationDeniedEvent,
    AuthorizationManager,
    InMemoryRateLimiter,
    InMemorySessionStore,
    InMemoryTokenStore,
    InMemoryUserProvider,
    LogoutSucceeded,
    MemoryAuthorizationStore,
    PasswordConfig,
    RateLimitConfig,
    SecurityAudit,
    SessionConfig,
    SessionManager,
    TokenCreated,
    TokenManager,
    TokenRevoked,
)


@dataclass
class AuthFixture:
    auth: Auth
    provider: InMemoryUserProvider
    sessions: SessionManager
    tokens: TokenManager
    events: list[object]
    user_id: str


async def make_auth(*, active: bool = True) -> AuthFixture:
    dispatcher = EventDispatcher()
    events: list[object] = []

    def capture(event: object) -> None:
        events.append(event)

    dispatcher.register(object, capture)
    audit = SecurityAudit(dispatcher)
    provider = InMemoryUserProvider()
    hasher = Argon2PasswordHasher(
        PasswordConfig(time_cost=1, memory_cost=8192, parallelism=1, hash_len=16, salt_len=8)
    )
    user = await provider.add(
        "ada@example.com",
        await hasher.hash("correct horse battery staple"),
        active=active,
    )
    sessions = SessionManager(SessionConfig(lifetime=60), InMemorySessionStore())
    tokens = TokenManager(InMemoryTokenStore())
    rate_config = RateLimitConfig(login_limit=2, login_window=60)
    manager = AuthManager(
        provider,
        hasher,
        sessions,
        tokens,
        audit=audit,
        rate_limiter=InMemoryRateLimiter(),
        rate_limit=rate_config,
    )
    authorization = AuthorizationManager(MemoryAuthorizationStore(), audit=audit)
    return AuthFixture(
        auth=Auth(manager, authorization),
        provider=provider,
        sessions=sessions,
        tokens=tokens,
        events=events,
        user_id=provider.user_id(user),
    )


def cookie_header(response: Response) -> str:
    header = response.headers.get("set-cookie")
    return header.split(";", 1)[0]


async def test_login_logout_and_session_authentication() -> None:
    fixture = await make_auth()
    request = Request(headers={"x-request-id": "req-1"})
    principal = await fixture.auth.login(
        request,
        "ada@example.com",
        "correct horse battery staple",
    )
    assert principal.id == fixture.user_id
    assert (await fixture.auth.user(request)).email == "ada@example.com"
    assert any(isinstance(event, AuthenticationSucceeded) for event in fixture.events)

    response = Response("ok")
    await fixture.sessions.commit(request, response)
    next_request = Request(headers={"cookie": cookie_header(response)})
    called = asyncio.Event()

    async def handler(req: Request) -> Response:
        assert await fixture.auth.check(req) is True
        called.set()
        return Response("ok")

    from klyro_security import SessionMiddleware

    await SessionMiddleware(fixture.sessions).handle(next_request, handler)
    assert called.is_set()

    await fixture.auth.logout(request)
    logout_response = Response("ok")
    await fixture.sessions.commit(request, logout_response)
    assert "Max-Age=0" in logout_response.headers.get("set-cookie")
    assert any(isinstance(event, LogoutSucceeded) for event in fixture.events)


async def test_invalid_login_rate_limit_and_inactive_user() -> None:
    fixture = await make_auth()
    for _ in range(2):
        with pytest.raises(Exception, match="Invalid credentials"):
            await fixture.auth.login(Request(), "ada@example.com", "wrong")
    with pytest.raises(Exception, match="Too Many Requests"):
        await fixture.auth.login(Request(), "ada@example.com", "wrong")
    assert sum(isinstance(event, AuthenticationFailed) for event in fixture.events) == 3

    inactive = await make_auth(active=False)
    with pytest.raises(Exception, match="Invalid credentials"):
        await inactive.auth.login(
            Request(),
            "ada@example.com",
            "correct horse battery staple",
        )


async def test_session_fixation_regenerates_identifier() -> None:
    fixture = await make_auth()
    request = Request()
    prelogin = await fixture.sessions.load(request)
    prelogin.set("cart", "value")
    response = Response()
    await fixture.sessions.commit(request, response)
    old_id = prelogin.id
    old_cookie = cookie_header(response)

    login_request = Request(headers={"cookie": old_cookie})
    await fixture.auth.login(login_request, "ada@example.com", "correct horse battery staple")
    login_response = Response()
    await fixture.sessions.commit(login_request, login_response)
    new_cookie = cookie_header(login_response)
    assert new_cookie != old_cookie
    assert await fixture.sessions.store.get(old_id) is None
    loaded = await fixture.sessions.load(Request(headers={"cookie": new_cookie}))
    assert loaded.user_id == fixture.user_id
    assert loaded.get("cart") == "value"


async def test_token_authentication_expiration_and_revocation() -> None:
    fixture = await make_auth()
    issued = await fixture.auth.issue_token(
        Request(),
        fixture.user_id,
        name="cli",
        expires_in=60,
    )
    assert issued.raw not in issued.record.token_hash
    request = Request(headers={"authorization": f"Bearer {issued.raw}"})
    principal = await fixture.auth.authenticate(request)
    assert principal is not None
    assert principal.id == fixture.user_id
    assert any(isinstance(event, TokenCreated) for event in fixture.events)

    assert await fixture.auth.revoke_token(
        issued.record.token_id,
        user_id=fixture.user_id,
    )
    assert (
        await fixture.auth.authenticate(Request(headers={"authorization": f"Bearer {issued.raw}"}))
        is None
    )
    assert any(isinstance(event, TokenRevoked) for event in fixture.events)

    short = await fixture.auth.issue_token(None, fixture.user_id, expires_in=0.02)
    await asyncio.sleep(0.03)
    assert (
        await fixture.auth.authenticate(Request(headers={"authorization": f"Bearer {short.raw}"}))
        is None
    )
    assert (
        await fixture.auth.authenticate(Request(headers={"authorization": "Bearer malformed"}))
        is None
    )


async def test_multiple_guards_and_authorization_deny_by_default() -> None:
    fixture = await make_auth()
    token = await fixture.auth.issue_token(None, fixture.user_id)
    request = Request(headers={"authorization": f"Bearer {token.raw}"})
    token_principal = await fixture.auth.authenticate(request)
    session_principal = await fixture.auth.authenticate(Request(), guard="session")
    assert token_principal is not None
    assert session_principal is None

    assert await fixture.auth.can(request, "users.update") is False
    with pytest.raises(Exception, match="Forbidden"):
        await fixture.auth.authorize(request, "users.update")

    store = fixture.auth.authorization.store
    await store.create_role("admin")
    await store.create_permission("users.update")
    await store.grant_permission("admin", "users.update")
    await store.assign_role(fixture.user_id, "admin")
    assert await fixture.auth.can(request, "users.update") is True
    await fixture.auth.authorize(request, "users.update")

    assert any(isinstance(event, AuthorizationDeniedEvent) for event in fixture.events)

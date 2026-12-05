from __future__ import annotations

import asyncio

import pytest

from klyro import Request, Response
from klyro_security import (
    InMemorySessionStore,
    SessionConfig,
    SessionError,
    SessionManager,
)


def _cookie(response: Response, name: str = "klyro_session") -> str:
    for header in response.headers.get_all("set-cookie"):
        if header.startswith(f"{name}="):
            return header
    raise AssertionError("session cookie was not set")


def _cookie_value(header: str) -> str:
    return header.split(";", 1)[0].split("=", 1)[1]


async def test_session_lifecycle_and_cookie_security() -> None:
    manager = SessionManager(
        SessionConfig(lifetime=60, idle_timeout=30),
        InMemorySessionStore(),
        trusted_proxies=("10.0.0.1",),
    )
    request = Request(scheme="https")
    session = await manager.load(request)
    session.set("user_id", 7)
    response = Response("ok")
    await manager.commit(request, response)
    header = _cookie(response)
    assert "HttpOnly" in header
    assert "Secure" in header
    assert "SameSite=Lax" in header
    assert "Max-Age=" in header

    next_request = Request(
        headers={"cookie": f"{manager.config.cookie_name}={_cookie_value(header)}"}
    )
    loaded = await manager.load(next_request)
    assert loaded.user_id == "7"
    assert loaded.id == session.id

    loaded.regenerate()
    regenerated = Response("ok")
    await manager.commit(next_request, regenerated)
    assert _cookie_value(_cookie(regenerated)) != session.id
    assert await manager.store.get(session.id) is None

    destroyed_request = Request(headers={"cookie": f"{manager.config.cookie_name}={loaded.id}"})
    destroyed = await manager.load(destroyed_request)
    destroyed.invalidate()
    expired = Response("ok")
    await manager.commit(destroyed_request, expired)
    assert "Max-Age=0" in _cookie(expired)
    assert await manager.store.get(loaded.id) is None


async def test_session_expiration_and_user_invalidation() -> None:
    store = InMemorySessionStore()
    manager = SessionManager(SessionConfig(lifetime=60), store)
    request = Request()
    session = await manager.load(request)
    session.set("user_id", "42")
    response = Response()
    await manager.commit(request, response)

    state = await store.get(session.id)
    assert state is not None
    state.created_at -= 120
    await store.set(state, 60)
    fresh = await manager.load(Request(headers={"cookie": f"klyro_session={session.id}"}))
    assert fresh.id != session.id

    logged_in = await manager.load(Request())
    logged_in.set("user_id", "42")
    response = Response()
    await manager.commit(Request(state={"session": logged_in}), response)
    await store.set(logged_in.state, 60)
    assert await manager.invalidate_user("42") == 1
    assert await store.get(logged_in.id) is None


async def test_session_idle_timeout_and_cookie_validation() -> None:
    store = InMemorySessionStore()
    manager = SessionManager(SessionConfig(lifetime=60, idle_timeout=5), store)
    request = Request()
    session = await manager.load(request)
    session.set("value", 1)
    await manager.commit(request, Response())
    state = await store.get(session.id)
    assert state is not None
    state.last_seen -= 10
    await store.set(state, 60)

    refreshed = await manager.load(Request(headers={"cookie": f"klyro_session={session.id}"}))
    assert refreshed.data == {}
    assert refreshed.id != session.id

    with pytest.raises(SessionError, match="SameSite=None"):
        SessionManager(
            SessionConfig(cookie_same_site="none", cookie_secure=False),
            InMemorySessionStore(),
        )

    with pytest.raises(SessionError, match="No active session"):
        await manager.load(Request(), create=False)


async def test_concurrent_session_updates_are_isolated() -> None:
    store = InMemorySessionStore()
    manager = SessionManager(SessionConfig(), store)

    async def create(index: int) -> str:
        request = Request()
        session = await manager.load(request)
        session.set("index", index)
        await manager.commit(request, Response())
        return session.id

    ids = await asyncio.gather(*(create(index) for index in range(20)))
    assert len(set(ids)) == 20
    for index, session_id in enumerate(ids):
        state = await store.get(session_id)
        assert state is not None
        assert state.data["index"] == index

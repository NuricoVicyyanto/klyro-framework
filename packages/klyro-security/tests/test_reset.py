from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pytest

from klyro import Request, Response
from klyro_infrastructure import EventDispatcher
from klyro_security import (
    Argon2PasswordHasher,
    InMemoryPasswordResetStore,
    InMemoryRateLimiter,
    InMemorySessionStore,
    InMemoryTokenStore,
    InMemoryUserProvider,
    PasswordChanged,
    PasswordConfig,
    PasswordResetCompleted,
    PasswordResetError,
    PasswordResetManager,
    PasswordResetRequested,
    RateLimitConfig,
    SecurityAudit,
    SessionConfig,
    SessionManager,
    TokenManager,
)


@dataclass
class SentReset:
    user: object
    token: str
    expires_at: datetime


class CapturingNotifier:
    def __init__(self) -> None:
        self.sent: list[SentReset] = []

    async def send(self, user: object, token: str, expires_at: datetime) -> None:
        self.sent.append(SentReset(user=user, token=token, expires_at=expires_at))


async def make_reset() -> tuple[
    PasswordResetManager,
    InMemoryUserProvider,
    CapturingNotifier,
    InMemoryPasswordResetStore,
    SessionManager,
    TokenManager,
    list[object],
    str,
]:
    hasher = Argon2PasswordHasher(
        PasswordConfig(time_cost=1, memory_cost=8192, parallelism=1, hash_len=16, salt_len=8)
    )
    provider = InMemoryUserProvider()
    user = await provider.add("ada@example.com", await hasher.hash("old-password"))
    user_id = provider.user_id(user)
    events: list[object] = []
    dispatcher = EventDispatcher()

    def capture(event: object) -> None:
        events.append(event)

    dispatcher.register(object, capture)
    audit = SecurityAudit(dispatcher)
    sessions = SessionManager(SessionConfig(), InMemorySessionStore())
    tokens = TokenManager(InMemoryTokenStore())
    store = InMemoryPasswordResetStore()
    notifier = CapturingNotifier()
    manager = PasswordResetManager(
        provider,
        hasher,
        tokens,
        sessions,
        store,
        notifier=notifier,
        audit=audit,
        rate_limiter=InMemoryRateLimiter(),
        rate_limit=RateLimitConfig(login_limit=10, login_window=60),
    )
    return manager, provider, notifier, store, sessions, tokens, events, user_id


async def test_reset_request_is_hashed_single_use_and_invalidates_credentials() -> None:
    manager, provider, notifier, store, sessions, tokens, events, user_id = await make_reset()
    session_request = Request()
    session = await sessions.load(session_request)
    session.set("user_id", user_id)
    await sessions.commit(session_request, Response())
    token = await tokens.issue(user_id)

    await manager.request("ada@example.com", request=Request(headers={"x-request-id": "r1"}))
    assert len(notifier.sent) == 1
    raw = notifier.sent[0].token
    assert raw not in repr(store._records)
    assert await sessions.store.get(session.id) is not None
    assert await tokens.authenticate(token.raw) is not None

    user = await manager.confirm(raw, "new-password")
    assert provider.password_hash(user) is not None
    assert await manager.passwords.verify(provider.password_hash(user) or "", "new-password")
    assert await tokens.authenticate(token.raw) is None
    assert await sessions.store.get(session.id) is None
    assert any(isinstance(event, PasswordResetRequested) for event in events)
    assert any(isinstance(event, PasswordResetCompleted) for event in events)
    assert any(isinstance(event, PasswordChanged) for event in events)

    with pytest.raises(PasswordResetError, match="Invalid or expired"):
        await manager.confirm(raw, "another-password")


async def test_reset_does_not_reveal_unknown_users_and_rate_limits() -> None:
    manager, _, notifier, _, _, _, events, _ = await make_reset()
    await manager.request("missing@example.com")
    assert notifier.sent == []
    assert not any(isinstance(event, PasswordResetRequested) for event in events)

    for _ in range(9):
        await manager.request("missing@example.com")
    with pytest.raises(Exception, match="Too Many Requests"):
        await manager.request("missing@example.com")


async def test_change_password_requires_current_password_and_invalidates_tokens() -> None:
    manager, provider, _, _, sessions, tokens, events, user_id = await make_reset()
    user = await provider.retrieve_by_id(user_id)
    assert user is not None
    token = await tokens.issue(user_id)

    with pytest.raises(PasswordResetError, match="Current password"):
        await manager.change_password(user, "wrong", "new-password")
    await manager.change_password(user, "old-password", "new-password")
    assert await manager.passwords.verify(provider.password_hash(user) or "", "new-password")
    assert await tokens.authenticate(token.raw) is None
    assert any(isinstance(event, PasswordChanged) for event in events)
    await sessions.close()

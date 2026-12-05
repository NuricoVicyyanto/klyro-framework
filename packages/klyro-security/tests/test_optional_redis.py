from __future__ import annotations

import os

import pytest

from klyro_security import (
    RedisPasswordResetStore,
    RedisRateLimiter,
    RedisSessionStore,
    SessionConfig,
    SessionManager,
    SessionState,
)

pytestmark = pytest.mark.skipif(
    not os.getenv("KLYRO_TEST_REDIS_URL"),
    reason="KLYRO_TEST_REDIS_URL is not configured",
)


async def test_redis_session_store_live() -> None:
    url = os.environ["KLYRO_TEST_REDIS_URL"]
    store = RedisSessionStore(url, prefix="klyro:test:session:")
    manager = SessionManager(SessionConfig(), store)
    try:
        state = SessionState(id="optional-session", data={"user_id": "1"})
        await store.set(state, 30)
        loaded = await store.get("optional-session")
        assert loaded is not None
        assert loaded.data["user_id"] == "1"
        assert await manager.invalidate_user("1") == 1
    finally:
        await store.close()


async def test_redis_rate_limiter_live() -> None:
    limiter = RedisRateLimiter(os.environ["KLYRO_TEST_REDIS_URL"], prefix="klyro:test:rate:")
    try:
        first = await limiter.hit("key", limit=1, window=30)
        second = await limiter.hit("key", limit=1, window=30)
        assert first.allowed is True
        assert second.allowed is False
        await limiter.reset("key")
    finally:
        await limiter.close()


async def test_redis_reset_store_live() -> None:
    store = RedisPasswordResetStore(
        os.environ["KLYRO_TEST_REDIS_URL"],
        prefix="klyro:test:reset:",
    )
    try:
        from klyro_security import PasswordResetRecord

        await store.create(
            PasswordResetRecord(user_id="1", token_hash="hash", expires_at=9999999999)
        )
        record = await store.consume("hash")
        assert record is not None
        assert record.user_id == "1"
        assert await store.consume("hash") is None
    finally:
        await store.close()

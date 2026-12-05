from __future__ import annotations

import asyncio

import pytest

from klyro_security import InMemoryTokenStore, TokenConfig, TokenError, TokenManager


async def test_tokens_store_only_hashes_and_support_revocation() -> None:
    store = InMemoryTokenStore()
    manager = TokenManager(store, TokenConfig(default_lifetime=60))
    issued = await manager.issue("7", name="first")

    record = await store.find(issued.record.token_id)
    assert record is not None
    assert record.token_hash != issued.raw
    assert issued.raw not in record.token_hash
    assert len(record.token_hash) == 64

    assert await manager.authenticate(issued.raw) is not None
    wrong_secret = issued.raw.rsplit(".", 1)[0] + ".wrong-secret-value-with-enough-length"
    assert await manager.authenticate(wrong_secret) is None

    second = await manager.issue("7", name="second")
    assert await manager.revoke_for_user("7") == 2
    assert await manager.authenticate(issued.raw) is None
    assert await manager.authenticate(second.raw) is None

    third = await manager.issue("7", name="third")
    assert await manager.revoke_raw(third.raw) is True
    assert await manager.authenticate(third.raw) is None


async def test_token_expiration_and_cleanup() -> None:
    manager = TokenManager(InMemoryTokenStore(), TokenConfig(default_lifetime=60))
    issued = await manager.issue("1", expires_in=0.01)
    await asyncio.sleep(0.02)
    assert await manager.authenticate(issued.raw) is None
    assert await manager.cleanup() == 1


async def test_token_manager_rejects_invalid_lifetimes_and_empty_user() -> None:
    manager = TokenManager(InMemoryTokenStore(), TokenConfig())
    with pytest.raises(TokenError, match="lifetime"):
        await manager.issue("1", expires_in=0)
    with pytest.raises(TokenError, match="user id"):
        await manager.issue("")
    assert await manager.revoke("missing") is False
    assert await manager.revoke_raw("not-a-token") is False
    assert await manager.authenticate("") is None

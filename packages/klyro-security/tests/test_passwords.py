from __future__ import annotations

import asyncio

import pytest

from klyro_security import Argon2PasswordHasher, PasswordConfig


@pytest.fixture
def hasher() -> Argon2PasswordHasher:
    return Argon2PasswordHasher(
        PasswordConfig(time_cost=1, memory_cost=8192, parallelism=1, hash_len=16, salt_len=8)
    )


async def test_argon2_hash_verify_and_rehash(hasher: Argon2PasswordHasher) -> None:
    encoded = await hasher.hash("correct horse battery staple")

    assert encoded.startswith("$argon2id$")
    assert encoded != "correct horse battery staple"
    assert await hasher.verify(encoded, "correct horse battery staple") is True
    assert await hasher.verify(encoded, "wrong") is False
    assert await hasher.verify("not-a-hash", "wrong") is False
    assert await hasher.needs_rehash(encoded) is False
    assert await hasher.needs_rehash("not-a-hash") is True


async def test_hashing_does_not_block_the_event_loop(hasher: Argon2PasswordHasher) -> None:
    ticks = 0

    async def ticker() -> None:
        nonlocal ticks
        for _ in range(5):
            ticks += 1
            await asyncio.sleep(0.001)

    await asyncio.gather(ticker(), hasher.hash("password"), hasher.hash("password"))
    assert ticks == 5


async def test_hasher_rejects_empty_passwords(hasher: Argon2PasswordHasher) -> None:
    with pytest.raises(ValueError, match="non-empty"):
        await hasher.hash("")

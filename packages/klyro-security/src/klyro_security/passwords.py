from __future__ import annotations

import asyncio
from typing import Protocol

from argon2 import PasswordHasher as Argon2Hasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from klyro_security.config import PasswordConfig

__all__ = ["Argon2PasswordHasher", "PasswordHasher"]


class PasswordHasher(Protocol):
    async def hash(self, password: str) -> str: ...

    async def verify(self, hashed: str, password: str) -> bool: ...

    async def needs_rehash(self, hashed: str) -> bool: ...


class Argon2PasswordHasher:
    """Argon2id password hashing executed outside the event loop."""

    def __init__(self, config: PasswordConfig | None = None) -> None:
        settings = config or PasswordConfig()
        self._hasher = Argon2Hasher(
            time_cost=settings.time_cost,
            memory_cost=settings.memory_cost,
            parallelism=settings.parallelism,
            hash_len=settings.hash_len,
            salt_len=settings.salt_len,
        )

    async def hash(self, password: str) -> str:
        if not isinstance(password, str) or not password:
            raise ValueError("Passwords must be non-empty strings")
        return await asyncio.to_thread(self._hasher.hash, password)

    async def verify(self, hashed: str, password: str) -> bool:
        if not isinstance(hashed, str) or not hashed or not isinstance(password, str):
            return False
        try:
            return await asyncio.to_thread(self._hasher.verify, hashed, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    async def needs_rehash(self, hashed: str) -> bool:
        if not isinstance(hashed, str) or not hashed:
            return True
        try:
            return await asyncio.to_thread(self._hasher.check_needs_rehash, hashed)
        except InvalidHashError:
            return True

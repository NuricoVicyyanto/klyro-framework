from __future__ import annotations

import asyncio
import hashlib
import json
import math
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol, runtime_checkable

from klyro import Request
from klyro_security.config import PasswordResetConfig, RateLimitConfig
from klyro_security.events import (
    PasswordChanged,
    PasswordResetCompleted,
    PasswordResetRequested,
    SecurityAudit,
)
from klyro_security.exceptions import PasswordResetError, RateLimitExceeded
from klyro_security.passwords import PasswordHasher
from klyro_security.rate_limit import RateLimiter
from klyro_security.sessions import SessionManager
from klyro_security.tokens import TokenManager
from klyro_security.users import UserProvider

__all__ = [
    "InMemoryPasswordResetStore",
    "NullResetNotifier",
    "PasswordResetManager",
    "PasswordResetRecord",
    "PasswordResetStore",
    "RedisPasswordResetStore",
    "ResetNotifier",
]


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class PasswordResetRecord:
    user_id: str
    token_hash: str
    expires_at: float


@runtime_checkable
class ResetNotifier(Protocol):
    async def send(self, user: Any, token: str, expires_at: datetime) -> None: ...


class NullResetNotifier:
    """No-op notifier used when the application wires its own mail delivery."""

    async def send(self, user: Any, token: str, expires_at: datetime) -> None:
        del user, token, expires_at
        return None


class PasswordResetStore(Protocol):
    async def create(self, record: PasswordResetRecord) -> None: ...

    async def consume(self, token_hash: str) -> PasswordResetRecord | None: ...

    async def delete_for_user(self, user_id: str) -> int: ...

    async def close(self) -> None: ...


class InMemoryPasswordResetStore:
    def __init__(self) -> None:
        self._records: dict[str, PasswordResetRecord] = {}
        self._lock = asyncio.Lock()

    async def create(self, record: PasswordResetRecord) -> None:
        async with self._lock:
            self._records[record.token_hash] = record

    async def consume(self, token_hash: str) -> PasswordResetRecord | None:
        async with self._lock:
            record = self._records.pop(token_hash, None)
            if record is None or record.expires_at <= time.time():
                return None
            return record

    async def delete_for_user(self, user_id: str) -> int:
        async with self._lock:
            hashes = [
                token_hash
                for token_hash, record in self._records.items()
                if record.user_id == str(user_id)
            ]
            for token_hash in hashes:
                del self._records[token_hash]
            return len(hashes)

    async def close(self) -> None:
        async with self._lock:
            self._records.clear()


class RedisPasswordResetStore:
    def __init__(self, url: str, *, prefix: str = "klyro:reset:") -> None:
        self.url = url
        self.prefix = prefix
        self._client: Any = None
        self._consume_script = """
        local value = redis.call('GET', KEYS[1])
        if value then redis.call('DEL', KEYS[1]) end
        return value
        """

    async def _redis(self) -> Any:
        if self._client is None:
            try:
                import redis.asyncio
            except ImportError as exc:
                raise PasswordResetError(
                    "Install klyro-security[redis] to use Redis reset tokens"
                ) from exc
            self._client = redis.asyncio.from_url(self.url, decode_responses=True)  # type: ignore[no-untyped-call]
        return self._client

    def _key(self, token_hash: str) -> str:
        return f"{self.prefix}{token_hash}"

    def _user_key(self, user_id: str) -> str:
        return f"{self.prefix}user:{user_id}"

    async def create(self, record: PasswordResetRecord) -> None:
        client = await self._redis()
        ttl = max(1, math.ceil(record.expires_at - time.time()))
        payload = json.dumps({"user_id": record.user_id, "expires_at": record.expires_at})
        await client.set(self._key(record.token_hash), payload, ex=ttl)
        user_key = self._user_key(record.user_id)
        await client.sadd(user_key, record.token_hash)
        await client.expire(user_key, ttl)

    async def consume(self, token_hash: str) -> PasswordResetRecord | None:
        client = await self._redis()
        raw = await client.eval(self._consume_script, 1, self._key(token_hash))
        if raw is None:
            return None
        try:
            payload = json.loads(raw)
            record = PasswordResetRecord(
                user_id=str(payload["user_id"]),
                token_hash=token_hash,
                expires_at=float(payload["expires_at"]),
            )
        except (TypeError, ValueError, KeyError):
            return None
        await client.srem(self._user_key(record.user_id), token_hash)
        return record if record.expires_at > time.time() else None

    async def delete_for_user(self, user_id: str) -> int:
        client = await self._redis()
        user_key = self._user_key(str(user_id))
        hashes = [str(item) for item in await client.smembers(user_key)]
        if hashes:
            await client.delete(*(self._key(token_hash) for token_hash in hashes))
        await client.delete(user_key)
        return len(hashes)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None


class PasswordResetManager:
    """Issue, validate, consume, and invalidate single-use reset tokens."""

    def __init__(
        self,
        provider: UserProvider,
        passwords: PasswordHasher,
        tokens: TokenManager,
        sessions: SessionManager,
        store: PasswordResetStore,
        *,
        config: PasswordResetConfig | None = None,
        notifier: ResetNotifier | None = None,
        audit: SecurityAudit | None = None,
        rate_limiter: RateLimiter | None = None,
        rate_limit: RateLimitConfig | None = None,
    ) -> None:
        self.provider = provider
        self.passwords = passwords
        self.tokens = tokens
        self.sessions = sessions
        self.store = store
        self.config = config or PasswordResetConfig()
        self.notifier = notifier or NullResetNotifier()
        self.audit = audit or SecurityAudit()
        self.rate_limiter = rate_limiter
        self.rate_limit = rate_limit or RateLimitConfig()

    async def request(
        self,
        identifier: str,
        *,
        request: Request | None = None,
    ) -> None:
        key = f"reset:{identifier.strip().lower()}"
        if self.rate_limiter is not None:
            result = await self.rate_limiter.hit(
                key,
                limit=self.rate_limit.login_limit,
                window=self.rate_limit.login_window,
            )
            if not result.allowed:
                raise RateLimitExceeded(result.retry_after)
        user = await self.provider.retrieve_by_identifier(identifier)
        if user is None or not self.provider.is_active(user):
            return
        user_id = self.provider.user_id(user)
        raw = secrets.token_urlsafe(48)
        expires_at = time.time() + self.config.lifetime
        await self.store.create(
            PasswordResetRecord(
                user_id=user_id,
                token_hash=_hash(raw),
                expires_at=expires_at,
            )
        )
        await self.audit.record(
            PasswordResetRequested(
                user_id=user_id,
                request_id=None if request is None else _request_id(request),
            )
        )
        await self.notifier.send(
            user,
            raw,
            datetime.fromtimestamp(expires_at, tz=UTC),
        )

    async def confirm(self, raw_token: str, new_password: str) -> Any:
        if not raw_token or not new_password:
            raise PasswordResetError("Invalid or expired password reset token")
        record = await self.store.consume(_hash(raw_token))
        if record is None:
            raise PasswordResetError("Invalid or expired password reset token")
        user = await self.provider.retrieve_by_id(record.user_id)
        if user is None or not self.provider.is_active(user):
            raise PasswordResetError("Invalid or expired password reset token")
        hashed = await self.passwords.hash(new_password)
        await self.provider.set_password_hash(user, hashed)
        await self.tokens.revoke_for_user(record.user_id)
        await self.sessions.invalidate_user(record.user_id)
        await self.store.delete_for_user(record.user_id)
        await self.audit.record(PasswordResetCompleted(user_id=record.user_id))
        await self.audit.record(PasswordChanged(user_id=record.user_id))
        return user

    async def change_password(
        self,
        user: Any,
        current_password: str,
        new_password: str,
        *,
        request: Request | None = None,
    ) -> None:
        user_id = self.provider.user_id(user)
        hashed = self.provider.password_hash(user)
        if hashed is None or not await self.passwords.verify(hashed, current_password):
            raise PasswordResetError("Current password is invalid")
        await self.provider.set_password_hash(user, await self.passwords.hash(new_password))
        await self.tokens.revoke_for_user(user_id)
        await self.sessions.invalidate_user(user_id)
        await self.audit.record(
            PasswordChanged(
                user_id=user_id,
                request_id=None if request is None else _request_id(request),
            )
        )

    async def close(self) -> None:
        await self.store.close()


def _request_id(request: Request) -> str | None:
    value = request.state.get("request_id")
    return None if value is None else str(value)

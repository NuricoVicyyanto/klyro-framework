from __future__ import annotations

import asyncio
import math
import time
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from klyro_security.config import RateLimitConfig
from klyro_security.exceptions import SecurityError

__all__ = [
    "InMemoryRateLimiter",
    "RateLimitResult",
    "RateLimiter",
    "RedisRateLimiter",
    "build_rate_limiter",
]


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int
    reset_at: float


@runtime_checkable
class RateLimiter(Protocol):
    async def hit(self, key: str, *, limit: int, window: float) -> RateLimitResult: ...

    async def reset(self, key: str) -> None: ...

    async def close(self) -> None: ...


class InMemoryRateLimiter:
    """Process-local fixed-window rate limiter for development and tests."""

    def __init__(self) -> None:
        self._hits: dict[str, tuple[int, float]] = {}
        self._lock = asyncio.Lock()

    async def hit(self, key: str, *, limit: int, window: float) -> RateLimitResult:
        if not key or limit < 1 or window <= 0:
            raise SecurityError("Rate limits require a key, positive limit, and window")
        now = time.monotonic()
        async with self._lock:
            count, reset_at = self._hits.get(key, (0, now + window))
            if now >= reset_at:
                count, reset_at = 0, now + window
            count += 1
            self._hits[key] = (count, reset_at)
            remaining = max(0, limit - count)
            retry_after = max(1, math.ceil(reset_at - now))
            return RateLimitResult(
                allowed=count <= limit,
                limit=limit,
                remaining=remaining,
                retry_after=retry_after,
                reset_at=reset_at,
            )

    async def reset(self, key: str) -> None:
        async with self._lock:
            self._hits.pop(key, None)

    async def close(self) -> None:
        async with self._lock:
            self._hits.clear()


class RedisRateLimiter:
    """Shared fixed-window rate limiter using redis.asyncio."""

    def __init__(self, url: str, *, prefix: str = "klyro:ratelimit:") -> None:
        self.url = url
        self.prefix = prefix
        self._client: Any = None
        self._script = """
        local current = redis.call('INCR', KEYS[1])
        if current == 1 then
          redis.call('EXPIRE', KEYS[1], ARGV[1])
        end
        local ttl = redis.call('TTL', KEYS[1])
        return {current, ttl}
        """

    async def _redis(self) -> Any:
        if self._client is None:
            try:
                import redis.asyncio
            except ImportError as exc:
                raise SecurityError(
                    "Install klyro-security[redis] to use Redis rate limits"
                ) from exc
            self._client = redis.asyncio.from_url(self.url, decode_responses=True)  # type: ignore[no-untyped-call]
        return self._client

    async def hit(self, key: str, *, limit: int, window: float) -> RateLimitResult:
        if not key or limit < 1 or window <= 0:
            raise SecurityError("Rate limits require a key, positive limit, and window")
        client = await self._redis()
        seconds = max(1, math.ceil(window))
        count, ttl = await client.eval(
            self._script,
            1,
            f"{self.prefix}{key}",
            seconds,
        )
        current = int(count)
        retry_after = max(1, int(ttl))
        return RateLimitResult(
            allowed=current <= limit,
            limit=limit,
            remaining=max(0, limit - current),
            retry_after=retry_after,
            reset_at=time.time() + retry_after,
        )

    async def reset(self, key: str) -> None:
        client = await self._redis()
        await client.delete(f"{self.prefix}{key}")

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None


def build_rate_limiter(config: RateLimitConfig) -> RateLimiter:
    if config.driver == "redis":
        if not config.redis_url:
            raise SecurityError("Redis rate limiting requires rate_limit.redis_url")
        return RedisRateLimiter(config.redis_url, prefix=config.prefix)
    return InMemoryRateLimiter()

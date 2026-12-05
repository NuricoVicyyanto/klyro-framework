from __future__ import annotations

import asyncio
import json
import math
import secrets
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import format_datetime
from typing import Any
from urllib.parse import unquote

from klyro import Request, Response
from klyro_security.config import SessionConfig
from klyro_security.exceptions import SessionError

__all__ = [
    "InMemorySessionStore",
    "RedisSessionStore",
    "Session",
    "SessionManager",
    "SessionState",
    "SessionStore",
]

STATE_KEY = "session"


def _now() -> float:
    return time.time()


def _parse_cookies(header: str) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for part in header.split(";"):
        name, separator, value = part.strip().partition("=")
        if separator and name:
            cookies[name] = unquote(value.strip())
    return cookies


def _cookie_header(
    name: str,
    value: str,
    *,
    path: str,
    domain: str | None,
    secure: bool,
    httponly: bool,
    same_site: str,
    max_age: int,
) -> str:
    parts = [
        f"{name}={value}",
        f"Path={path}",
        f"Max-Age={max_age}",
        f"SameSite={same_site.capitalize()}",
    ]
    if domain:
        parts.append(f"Domain={domain}")
    if secure:
        parts.append("Secure")
    if httponly:
        parts.append("HttpOnly")
    return "; ".join(parts)


def _expired_cookie(
    name: str,
    *,
    path: str,
    domain: str | None,
    secure: bool,
    httponly: bool,
) -> str:
    parts = [
        f"{name}=",
        f"Path={path}",
        "Max-Age=0",
        f"Expires={format_datetime(datetime(1970, 1, 1, tzinfo=UTC), usegmt=True)}",
    ]
    if domain:
        parts.append(f"Domain={domain}")
    if secure:
        parts.append("Secure")
    if httponly:
        parts.append("HttpOnly")
    return "; ".join(parts)


@dataclass(slots=True)
class SessionState:
    id: str
    data: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=_now)
    last_seen: float = field(default_factory=_now)

    def to_record(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "data": self.data,
            "created_at": self.created_at,
            "last_seen": self.last_seen,
        }

    @classmethod
    def from_record(cls, record: dict[str, Any]) -> SessionState:
        return cls(
            id=str(record["id"]),
            data=dict(record.get("data") or {}),
            created_at=float(record["created_at"]),
            last_seen=float(record["last_seen"]),
        )


class SessionStore(ABC):
    @abstractmethod
    async def get(self, session_id: str) -> SessionState | None: ...

    @abstractmethod
    async def set(self, state: SessionState, ttl: float) -> None: ...

    @abstractmethod
    async def delete(self, session_id: str) -> None: ...

    @abstractmethod
    async def delete_for_user(self, user_id: str) -> int: ...

    @abstractmethod
    async def close(self) -> None: ...


class InMemorySessionStore(SessionStore):
    """Process-local session store for development and tests."""

    def __init__(self) -> None:
        self._records: dict[str, tuple[SessionState, float]] = {}
        self._lock = asyncio.Lock()

    async def get(self, session_id: str) -> SessionState | None:
        async with self._lock:
            record = self._records.get(session_id)
            if record is None:
                return None
            state, expires_at = record
            if expires_at <= _now():
                self._records.pop(session_id, None)
                return None
            return SessionState.from_record(state.to_record())

    async def set(self, state: SessionState, ttl: float) -> None:
        async with self._lock:
            self._records[state.id] = (
                SessionState.from_record(state.to_record()),
                _now() + max(1.0, ttl),
            )

    async def delete(self, session_id: str) -> None:
        async with self._lock:
            self._records.pop(session_id, None)

    async def delete_for_user(self, user_id: str) -> int:
        async with self._lock:
            expired = [
                session_id
                for session_id, (state, _) in self._records.items()
                if str(state.data.get("user_id")) == str(user_id)
            ]
            for session_id in expired:
                del self._records[session_id]
            return len(expired)

    async def close(self) -> None:
        async with self._lock:
            self._records.clear()


class RedisSessionStore(SessionStore):
    """Shared session store using redis.asyncio and JSON records."""

    def __init__(self, url: str, *, prefix: str = "klyro:session:") -> None:
        self.url = url
        self.prefix = prefix
        self._client: Any = None

    async def _redis(self) -> Any:
        if self._client is None:
            try:
                import redis.asyncio
            except ImportError as exc:
                raise SessionError("Install klyro-security[redis] to use Redis sessions") from exc
            self._client = redis.asyncio.from_url(self.url, decode_responses=True)  # type: ignore[no-untyped-call]
        return self._client

    def _key(self, session_id: str) -> str:
        return f"{self.prefix}{session_id}"

    def _user_key(self, user_id: str) -> str:
        return f"{self.prefix}user:{user_id}"

    async def get(self, session_id: str) -> SessionState | None:
        client = await self._redis()
        raw = await client.get(self._key(session_id))
        if raw is None:
            return None
        try:
            return SessionState.from_record(json.loads(raw))
        except (TypeError, ValueError, KeyError):
            await client.delete(self._key(session_id))
            return None

    async def set(self, state: SessionState, ttl: float) -> None:
        client = await self._redis()
        key = self._key(state.id)
        await client.set(key, json.dumps(state.to_record()), ex=max(1, math.ceil(ttl)))
        user_id = state.data.get("user_id")
        if user_id is not None:
            user_key = self._user_key(str(user_id))
            await client.sadd(user_key, state.id)
            await client.expire(user_key, max(1, math.ceil(ttl)))

    async def delete(self, session_id: str) -> None:
        client = await self._redis()
        raw = await client.get(self._key(session_id))
        if raw is not None:
            try:
                user_id = json.loads(raw).get("data", {}).get("user_id")
            except (TypeError, ValueError):
                user_id = None
            if user_id is not None:
                await client.srem(self._user_key(str(user_id)), session_id)
        await client.delete(self._key(session_id))

    async def delete_for_user(self, user_id: str) -> int:
        client = await self._redis()
        user_key = self._user_key(str(user_id))
        session_ids = [str(item) for item in await client.smembers(user_key)]
        if session_ids:
            await client.delete(*(self._key(session_id) for session_id in session_ids))
        await client.delete(user_key)
        return len(session_ids)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None


class Session:
    """A mutable session snapshot committed by :class:`SessionManager`."""

    __slots__ = (
        "_destroyed",
        "_existing",
        "_modified",
        "_original_id",
        "_regenerated",
        "data",
        "state",
    )

    def __init__(self, state: SessionState, *, existing: bool = False) -> None:
        self.state = state
        self.data = state.data
        self._original_id = state.id
        self._modified = False
        self._destroyed = False
        self._regenerated = False
        self._existing = existing

    @property
    def id(self) -> str:
        return self.state.id

    @property
    def user_id(self) -> str | None:
        value = self.data.get("user_id")
        return None if value is None else str(value)

    @property
    def is_authenticated(self) -> bool:
        return self.user_id is not None

    @property
    def modified(self) -> bool:
        return self._modified or self._regenerated or self._destroyed

    @property
    def destroyed(self) -> bool:
        return self._destroyed

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        if self._destroyed:
            raise SessionError("Cannot modify a destroyed session")
        self.data[key] = value
        self._modified = True

    def pop(self, key: str, default: Any = None) -> Any:
        if self._destroyed:
            raise SessionError("Cannot modify a destroyed session")
        value = self.data.pop(key, default)
        self._modified = True
        return value

    def clear(self) -> None:
        if self._destroyed:
            return
        self.data.clear()
        self._modified = True

    def regenerate(self) -> str:
        """Rotate the session identifier while preserving session data."""
        if self._destroyed:
            raise SessionError("Cannot regenerate a destroyed session")
        self.state.id = secrets.token_urlsafe(48)
        self._regenerated = True
        self._modified = True
        return self.state.id

    def invalidate(self) -> None:
        """Destroy the session and expire its cookie on commit."""
        self.data.clear()
        self._destroyed = True
        self._modified = True


class SessionManager:
    """Load, commit, expire, and invalidate sessions for HTTP requests."""

    def __init__(
        self,
        config: SessionConfig,
        store: SessionStore,
        *,
        force_secure: bool = False,
        trusted_proxies: tuple[str, ...] = (),
    ) -> None:
        self.config = config
        self.store = store
        self.force_secure = force_secure
        self.trusted_proxies = trusted_proxies
        if config.cookie_same_site == "none" and not (config.cookie_secure or force_secure):
            raise SessionError("SameSite=None cookies require Secure cookies")

    async def load(self, request: Request, *, create: bool = True) -> Session:
        existing = request.state.get(STATE_KEY)
        if isinstance(existing, Session):
            return existing
        cookies = _parse_cookies(request.headers.get("cookie", ""))
        session_id = cookies.get(self.config.cookie_name)
        now = _now()
        if session_id:
            state = await self.store.get(session_id)
            if state is not None:
                if (
                    now - state.created_at > self.config.lifetime
                    or now - state.last_seen > self.config.idle_timeout
                ):
                    await self.store.delete(session_id)
                else:
                    state.last_seen = now
                    session = Session(state, existing=True)
                    request.state[STATE_KEY] = session
                    return session
        if not create:
            raise SessionError("No active session")
        state = SessionState(id=secrets.token_urlsafe(48), created_at=now, last_seen=now)
        session = Session(state)
        request.state[STATE_KEY] = session
        return session

    async def commit(self, request: Request, response: Response) -> None:
        session = request.state.get(STATE_KEY)
        if not isinstance(session, Session):
            return
        secure = self._secure(request)
        now = _now()
        if session.destroyed:
            await self.store.delete(session._original_id)
            if session.id != session._original_id:
                await self.store.delete(session.id)
            response.headers.append(
                "Set-Cookie",
                _expired_cookie(
                    self.config.cookie_name,
                    path=self.config.cookie_path,
                    domain=self.config.cookie_domain,
                    secure=secure,
                    httponly=self.config.cookie_httponly,
                ),
            )
            return
        if (
            not session.data
            and not session._existing
            and not session._regenerated
            and not session.destroyed
        ):
            return
        if session._regenerated and session.id != session._original_id:
            await self.store.delete(session._original_id)
        session.state.last_seen = now
        remaining = min(
            self.config.lifetime - (now - session.state.created_at),
            self.config.idle_timeout,
        )
        if remaining <= 0:
            await self.store.delete(session.id)
            return
        await self.store.set(session.state, remaining)
        max_age = max(0, int(remaining))
        response.headers.append(
            "Set-Cookie",
            _cookie_header(
                self.config.cookie_name,
                session.id,
                path=self.config.cookie_path,
                domain=self.config.cookie_domain,
                secure=secure,
                httponly=self.config.cookie_httponly,
                same_site=self.config.cookie_same_site,
                max_age=max_age,
            ),
        )

    async def invalidate_user(self, user_id: str) -> int:
        return await self.store.delete_for_user(user_id)

    def _secure(self, request: Request) -> bool:
        from klyro_security.security import request_is_secure

        return (
            self.config.cookie_secure
            or self.force_secure
            or request_is_secure(request, self.trusted_proxies)
        )

    async def close(self) -> None:
        await self.store.close()

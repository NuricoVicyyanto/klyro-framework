from __future__ import annotations

import asyncio
import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from klyro_database import DatabaseManager
from klyro_security.config import TokenConfig
from klyro_security.exceptions import TokenError
from klyro_security.models import ApiToken

__all__ = [
    "DatabaseTokenStore",
    "InMemoryTokenStore",
    "IssuedToken",
    "TokenManager",
    "TokenRecord",
    "TokenStore",
]


def _now() -> datetime:
    return datetime.now(UTC)


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class TokenRecord:
    token_id: str
    user_id: str
    token_hash: str
    name: str | None = None
    expires_at: datetime | None = None
    revoked_at: datetime | None = None
    last_used_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class IssuedToken:
    raw: str
    record: TokenRecord


class TokenStore:
    async def create(self, record: TokenRecord) -> None:
        raise NotImplementedError

    async def find(self, token_id: str) -> TokenRecord | None:
        raise NotImplementedError

    async def revoke(self, token_id: str) -> bool:
        raise NotImplementedError

    async def revoke_for_user(self, user_id: str) -> int:
        raise NotImplementedError

    async def mark_used(self, token_id: str, used_at: datetime) -> None:
        raise NotImplementedError

    async def delete_expired(self, now: datetime) -> int:
        raise NotImplementedError

    async def close(self) -> None:
        return None


class InMemoryTokenStore(TokenStore):
    def __init__(self) -> None:
        self._records: dict[str, TokenRecord] = {}
        self._lock = asyncio.Lock()

    async def create(self, record: TokenRecord) -> None:
        async with self._lock:
            if record.token_id in self._records:
                raise TokenError("Token identifier collision")
            self._records[record.token_id] = record

    async def find(self, token_id: str) -> TokenRecord | None:
        async with self._lock:
            return self._records.get(token_id)

    async def revoke(self, token_id: str) -> bool:
        async with self._lock:
            record = self._records.get(token_id)
            if record is None or record.revoked_at is not None:
                return False
            self._records[token_id] = TokenRecord(
                token_id=record.token_id,
                user_id=record.user_id,
                token_hash=record.token_hash,
                name=record.name,
                expires_at=record.expires_at,
                revoked_at=_now(),
                last_used_at=record.last_used_at,
            )
            return True

    async def revoke_for_user(self, user_id: str) -> int:
        async with self._lock:
            now = _now()
            count = 0
            for token_id, record in list(self._records.items()):
                if record.user_id == str(user_id) and record.revoked_at is None:
                    self._records[token_id] = TokenRecord(
                        token_id=record.token_id,
                        user_id=record.user_id,
                        token_hash=record.token_hash,
                        name=record.name,
                        expires_at=record.expires_at,
                        revoked_at=now,
                        last_used_at=record.last_used_at,
                    )
                    count += 1
            return count

    async def mark_used(self, token_id: str, used_at: datetime) -> None:
        async with self._lock:
            record = self._records.get(token_id)
            if record is not None:
                self._records[token_id] = TokenRecord(
                    token_id=record.token_id,
                    user_id=record.user_id,
                    token_hash=record.token_hash,
                    name=record.name,
                    expires_at=record.expires_at,
                    revoked_at=record.revoked_at,
                    last_used_at=used_at,
                )

    async def delete_expired(self, now: datetime) -> int:
        async with self._lock:
            expired: list[str] = []
            for token_id, record in self._records.items():
                expires_at = _utc(record.expires_at)
                if expires_at is not None and expires_at <= now:
                    expired.append(token_id)
            for token_id in expired:
                del self._records[token_id]
            return len(expired)

    async def close(self) -> None:
        async with self._lock:
            self._records.clear()


class DatabaseTokenStore(TokenStore):
    def __init__(
        self,
        manager: DatabaseManager,
        *,
        model: type[ApiToken] = ApiToken,
        connection: str | None = None,
    ) -> None:
        self.manager = manager
        self.model = model
        self.connection = connection

    @staticmethod
    def _record(row: ApiToken) -> TokenRecord:
        return TokenRecord(
            token_id=str(row.token_id),
            user_id=str(row.user_id),
            token_hash=str(row.token_hash),
            name=row.name,
            expires_at=_utc(row.expires_at),
            revoked_at=_utc(row.revoked_at),
            last_used_at=_utc(row.last_used_at),
        )

    async def create(self, record: TokenRecord) -> None:
        async with self.manager.transaction(self.connection) as session:
            await session.query(self.model).create(
                token_id=record.token_id,
                user_id=record.user_id,
                token_hash=record.token_hash,
                name=record.name,
                expires_at=record.expires_at,
                revoked_at=record.revoked_at,
                last_used_at=record.last_used_at,
            )

    async def find(self, token_id: str) -> TokenRecord | None:
        async with self.manager.session(self.connection) as session:
            row = await session.query(self.model).where(self.model.token_id == token_id).first()
            return None if row is None else self._record(row)

    async def revoke(self, token_id: str) -> bool:
        async with self.manager.transaction(self.connection) as session:
            row = await session.query(self.model).where(self.model.token_id == token_id).first()
            if row is None or row.revoked_at is not None:
                return False
            row.revoked_at = _now()
            await session.flush()
            return True

    async def revoke_for_user(self, user_id: str) -> int:
        async with self.manager.transaction(self.connection) as session:
            return (
                await session.query(self.model)
                .where(
                    self.model.user_id == str(user_id),
                    self.model.revoked_at.is_(None),
                )
                .update(revoked_at=_now())
            )

    async def mark_used(self, token_id: str, used_at: datetime) -> None:
        async with self.manager.transaction(self.connection) as session:
            await (
                session.query(self.model)
                .where(self.model.token_id == token_id)
                .update(last_used_at=used_at)
            )

    async def delete_expired(self, now: datetime) -> int:
        async with self.manager.transaction(self.connection) as session:
            return await session.query(self.model).where(self.model.expires_at <= now).delete()

    async def close(self) -> None:
        return None


class TokenManager:
    """Issue, authenticate, and revoke hashed API bearer tokens."""

    def __init__(
        self,
        store: TokenStore,
        config: TokenConfig | None = None,
    ) -> None:
        self.store = store
        self.config = config or TokenConfig()

    async def issue(
        self,
        user_id: str,
        *,
        name: str | None = None,
        expires_in: float | None = None,
    ) -> IssuedToken:
        if not str(user_id):
            raise TokenError("Tokens require a user id")
        token_id = secrets.token_urlsafe(12)
        secret = secrets.token_urlsafe(32)
        raw = f"{self.config.prefix}.{token_id}.{secret}"
        lifetime = self.config.default_lifetime if expires_in is None else expires_in
        if lifetime is not None and lifetime <= 0:
            raise TokenError("Token lifetime must be positive")
        expires_at = None if lifetime is None else _now() + timedelta(seconds=lifetime)
        record = TokenRecord(
            token_id=token_id,
            user_id=str(user_id),
            token_hash=_hash(raw),
            name=name,
            expires_at=expires_at,
        )
        await self.store.create(record)
        return IssuedToken(raw=raw, record=record)

    async def authenticate(self, raw: str) -> TokenRecord | None:
        parsed = self._parse(raw)
        if parsed is None:
            return None
        token_id, secret = parsed
        record = await self.store.find(token_id)
        if record is None or record.revoked_at is not None:
            return None
        if not secrets.compare_digest(
            record.token_hash, _hash(f"{self.config.prefix}.{token_id}.{secret}")
        ):
            return None
        expires_at = _utc(record.expires_at)
        if expires_at is not None and expires_at <= _now():
            return None
        await self.store.mark_used(token_id, _now())
        return record

    async def revoke(self, token_id: str) -> bool:
        return await self.store.revoke(token_id)

    async def revoke_raw(self, raw: str) -> bool:
        parsed = self._parse(raw)
        return False if parsed is None else await self.store.revoke(parsed[0])

    async def revoke_for_user(self, user_id: str) -> int:
        return await self.store.revoke_for_user(user_id)

    async def cleanup(self) -> int:
        return await self.store.delete_expired(_now())

    def _parse(self, raw: str) -> tuple[str, str] | None:
        parts = raw.split(".")
        if len(parts) != 3 or parts[0] != self.config.prefix:
            return None
        token_id, secret = parts[1], parts[2]
        if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", token_id):
            return None
        if not re.fullmatch(r"[A-Za-z0-9_-]{20,128}", secret):
            return None
        return token_id, secret

    async def close(self) -> None:
        await self.store.close()

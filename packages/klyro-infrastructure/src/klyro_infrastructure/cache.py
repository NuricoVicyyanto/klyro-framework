from __future__ import annotations

import asyncio
import json
import time
from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any, TypeVar

from klyro import Config
from klyro_infrastructure.config import CacheConfig, CacheStoreConfig
from klyro_infrastructure.exceptions import CacheError, CacheSerializationError

T = TypeVar("T")


def _prefix(prefix: str, namespace: str | None) -> str:
    return f"{prefix}:{namespace}" if namespace else prefix


def _key(prefix: str, key: str, namespace: str | None) -> str:
    if not isinstance(key, str) or not key:
        raise CacheError("Cache keys must be non-empty strings")
    if any(ord(character) < 32 for character in key):
        raise CacheError("Cache keys cannot contain control characters")
    if namespace:
        if any(ord(character) < 32 for character in namespace):
            raise CacheError("Cache namespaces cannot contain control characters")
        return f"{prefix}:{namespace}:{key}"
    return f"{prefix}:{key}"


class CacheSerializer:
    """JSON-only cache serializer; refuses unsafe pickle payloads."""

    def dumps(self, value: Any) -> bytes:
        try:
            return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise CacheSerializationError(
                f"Cache values must be JSON serializable: {type(exc).__name__}"
            ) from exc

    def loads(self, value: bytes) -> Any:
        try:
            return json.loads(value)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise CacheSerializationError("Cached value is not valid JSON") from exc


class CacheStore(ABC):
    """Async cache driver contract."""

    def __init__(self, config: CacheStoreConfig) -> None:
        self.config = config
        self.prefix = config.prefix
        self.default_ttl = config.default_ttl
        self.serializer = CacheSerializer()

    def key(self, key: str, namespace: str | None = None) -> str:
        return _key(self.prefix, key, namespace)

    @abstractmethod
    async def start(self) -> None: ...

    @abstractmethod
    async def close(self) -> None: ...

    @abstractmethod
    async def get(
        self, key: str, default: T | None = None, *, namespace: str | None = None
    ) -> Any: ...

    @abstractmethod
    async def set(
        self, key: str, value: Any, *, ttl: float | None = None, namespace: str | None = None
    ) -> None: ...

    @abstractmethod
    async def delete(self, key: str, *, namespace: str | None = None) -> bool: ...

    @abstractmethod
    async def exists(self, key: str, *, namespace: str | None = None) -> bool: ...

    @abstractmethod
    async def clear(self, *, namespace: str | None = None) -> int: ...

    @abstractmethod
    async def increment(
        self, key: str, amount: int = 1, *, ttl: float | None = None, namespace: str | None = None
    ) -> int: ...

    @abstractmethod
    async def ttl(self, key: str, *, namespace: str | None = None) -> float | None: ...

    @abstractmethod
    async def ping(self) -> bool: ...


class InMemoryCache(CacheStore):
    """A process-local async cache with TTL and atomic increments."""

    def __init__(self, config: CacheStoreConfig) -> None:
        super().__init__(config)
        self._data: dict[str, tuple[bytes, float | None]] = {}
        self._lock = asyncio.Lock()
        self._closed = False

    async def start(self) -> None:
        self._closed = False

    async def close(self) -> None:
        async with self._lock:
            self._data.clear()
            self._closed = True

    def _ensure_open(self) -> None:
        if self._closed:
            raise CacheError("Cache store is closed")

    def _expiry(self, ttl: float | None) -> float | None:
        effective = self.default_ttl if ttl is None else ttl
        return None if not effective else time.monotonic() + effective

    def _live(self, key: str) -> tuple[bytes, float | None] | None:
        entry = self._data.get(key)
        if entry is None:
            return None
        value, expires_at = entry
        if expires_at is not None and expires_at <= time.monotonic():
            self._data.pop(key, None)
            return None
        return value, expires_at

    async def get(self, key: str, default: T | None = None, *, namespace: str | None = None) -> Any:
        self._ensure_open()
        async with self._lock:
            entry = self._live(self.key(key, namespace))
            if entry is None:
                return default
            return self.serializer.loads(entry[0])

    async def set(
        self, key: str, value: Any, *, ttl: float | None = None, namespace: str | None = None
    ) -> None:
        self._ensure_open()
        encoded = self.serializer.dumps(value)
        async with self._lock:
            self._data[self.key(key, namespace)] = (encoded, self._expiry(ttl))

    async def delete(self, key: str, *, namespace: str | None = None) -> bool:
        self._ensure_open()
        async with self._lock:
            return self._data.pop(self.key(key, namespace), None) is not None

    async def exists(self, key: str, *, namespace: str | None = None) -> bool:
        self._ensure_open()
        async with self._lock:
            return self._live(self.key(key, namespace)) is not None

    async def clear(self, *, namespace: str | None = None) -> int:
        self._ensure_open()
        prefix = _prefix(self.prefix, namespace)
        async with self._lock:
            keys = [key for key in self._data if key == prefix or key.startswith(prefix + ":")]
            for key in keys:
                del self._data[key]
            return len(keys)

    async def increment(
        self, key: str, amount: int = 1, *, ttl: float | None = None, namespace: str | None = None
    ) -> int:
        self._ensure_open()
        if not isinstance(amount, int):
            raise CacheError("Cache increment amount must be an integer")
        resolved = self.key(key, namespace)
        async with self._lock:
            entry = self._live(resolved)
            current = 0 if entry is None else self.serializer.loads(entry[0])
            if not isinstance(current, int) or isinstance(current, bool):
                raise CacheError("Cache value is not an integer")
            new_value = current + amount
            expires_at = entry[1] if entry is not None and ttl is None else self._expiry(ttl)
            self._data[resolved] = (self.serializer.dumps(new_value), expires_at)
            return new_value

    async def ttl(self, key: str, *, namespace: str | None = None) -> float | None:
        self._ensure_open()
        async with self._lock:
            entry = self._live(self.key(key, namespace))
            if entry is None:
                return None
            expires_at = entry[1]
            return None if expires_at is None else max(0.0, expires_at - time.monotonic())

    async def ping(self) -> bool:
        return not self._closed


class NullCache(CacheStore):
    """Explicitly disabled cache."""

    async def start(self) -> None:
        return None

    async def close(self) -> None:
        return None

    async def get(self, key: str, default: T | None = None, *, namespace: str | None = None) -> Any:
        return default

    async def set(
        self, key: str, value: Any, *, ttl: float | None = None, namespace: str | None = None
    ) -> None:
        return None

    async def delete(self, key: str, *, namespace: str | None = None) -> bool:
        return False

    async def exists(self, key: str, *, namespace: str | None = None) -> bool:
        return False

    async def clear(self, *, namespace: str | None = None) -> int:
        return 0

    async def increment(
        self, key: str, amount: int = 1, *, ttl: float | None = None, namespace: str | None = None
    ) -> int:
        return 0

    async def ttl(self, key: str, *, namespace: str | None = None) -> float | None:
        return None

    async def ping(self) -> bool:
        return True


class RedisCache(CacheStore):
    """Redis async cache adapter.

    Requires the ``redis`` extra. Live integration is only claimed when
    ``KLYRO_TEST_REDIS_URL`` tests run against a real service.
    """

    def __init__(self, config: CacheStoreConfig) -> None:
        super().__init__(config)
        if not config.url:
            raise CacheError("Redis cache requires cache.url")
        self._client: Any = None

    async def start(self) -> None:
        if self._client is not None:
            return
        try:
            import redis.asyncio as redis
        except ImportError as exc:
            raise CacheError("Install klyro-infrastructure[redis] to use Redis cache") from exc
        try:
            self._client = redis.from_url(self.config.url or "", decode_responses=False)  # type: ignore[no-untyped-call]
            await self._client.ping()
        except Exception as exc:
            raise CacheError(f"Could not connect to Redis cache: {type(exc).__name__}") from exc

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _client_required(self) -> Any:
        if self._client is None:
            raise CacheError("Redis cache is not started")
        return self._client

    async def get(self, key: str, default: T | None = None, *, namespace: str | None = None) -> Any:
        try:
            raw = await self._client_required().get(self.key(key, namespace))
        except CacheError:
            raise
        except Exception as exc:
            raise CacheError(f"Redis cache get failed: {type(exc).__name__}") from exc
        return default if raw is None else self.serializer.loads(raw)

    async def set(
        self, key: str, value: Any, *, ttl: float | None = None, namespace: str | None = None
    ) -> None:
        encoded = self.serializer.dumps(value)
        effective = self.default_ttl if ttl is None else ttl
        options = {} if not effective else {"px": max(1, int(effective * 1000))}
        try:
            await self._client_required().set(self.key(key, namespace), encoded, **options)
        except CacheError:
            raise
        except Exception as exc:
            raise CacheError(f"Redis cache set failed: {type(exc).__name__}") from exc

    async def delete(self, key: str, *, namespace: str | None = None) -> bool:
        try:
            return bool(await self._client_required().delete(self.key(key, namespace)))
        except CacheError:
            raise
        except Exception as exc:
            raise CacheError(f"Redis cache delete failed: {type(exc).__name__}") from exc

    async def exists(self, key: str, *, namespace: str | None = None) -> bool:
        try:
            return bool(await self._client_required().exists(self.key(key, namespace)))
        except CacheError:
            raise
        except Exception as exc:
            raise CacheError(f"Redis cache exists failed: {type(exc).__name__}") from exc

    async def clear(self, *, namespace: str | None = None) -> int:
        prefix = _prefix(self.prefix, namespace)
        removed = 0
        try:
            client = self._client_required()
            async for raw in client.scan_iter(match=f"{prefix}:*", count=200):
                removed += int(await client.delete(raw))
        except CacheError:
            raise
        except Exception as exc:
            raise CacheError(f"Redis cache clear failed: {type(exc).__name__}") from exc
        return removed

    async def increment(
        self, key: str, amount: int = 1, *, ttl: float | None = None, namespace: str | None = None
    ) -> int:
        if not isinstance(amount, int):
            raise CacheError("Cache increment amount must be an integer")
        effective = self.default_ttl if ttl is None else ttl
        script = """
        local value = redis.call('GET', KEYS[1])
        local result = redis.call('INCRBY', KEYS[1], ARGV[1])
        if not value and tonumber(ARGV[2]) > 0 then
          redis.call('PEXPIRE', KEYS[1], ARGV[2])
        end
        return result
        """
        try:
            result = await self._client_required().eval(
                script,
                1,
                self.key(key, namespace),
                amount,
                0 if not effective else max(1, int(effective * 1000)),
            )
        except CacheError:
            raise
        except Exception as exc:
            raise CacheError(f"Redis cache increment failed: {type(exc).__name__}") from exc
        return int(result)

    async def ttl(self, key: str, *, namespace: str | None = None) -> float | None:
        try:
            value = int(await self._client_required().pttl(self.key(key, namespace)))
        except CacheError:
            raise
        except Exception as exc:
            raise CacheError(f"Redis cache ttl failed: {type(exc).__name__}") from exc
        return None if value < 0 else value / 1000

    async def ping(self) -> bool:
        try:
            return bool(await self._client_required().ping())
        except Exception:
            return False


class CacheNamespace:
    """Namespace-scoped view over one cache store."""

    __slots__ = ("_namespace", "_store")

    def __init__(self, store: CacheStore, namespace: str) -> None:
        if not namespace:
            raise CacheError("Cache namespace must be non-empty")
        self._store = store
        self._namespace = namespace

    async def get(self, key: str, default: T | None = None) -> Any:
        return await self._store.get(key, default, namespace=self._namespace)

    async def set(self, key: str, value: Any, *, ttl: float | None = None) -> None:
        await self._store.set(key, value, ttl=ttl, namespace=self._namespace)

    async def delete(self, key: str) -> bool:
        return await self._store.delete(key, namespace=self._namespace)

    async def exists(self, key: str) -> bool:
        return await self._store.exists(key, namespace=self._namespace)

    async def clear(self) -> int:
        return await self._store.clear(namespace=self._namespace)

    async def increment(self, key: str, amount: int = 1, *, ttl: float | None = None) -> int:
        return await self._store.increment(key, amount, ttl=ttl, namespace=self._namespace)

    async def ttl(self, key: str) -> float | None:
        return await self._store.ttl(key, namespace=self._namespace)


class FailoverCache(CacheStore):
    """Use a fallback store when the primary store raises a cache error."""

    def __init__(self, primary: CacheStore, fallback: CacheStore) -> None:
        self.primary = primary
        self.fallback = fallback
        self.config = primary.config
        self.prefix = primary.prefix
        self.default_ttl = primary.default_ttl
        self.serializer = primary.serializer

    async def start(self) -> None:
        await self.primary.start()
        await self.fallback.start()

    async def close(self) -> None:
        await self.primary.close()
        await self.fallback.close()

    async def get(self, key: str, default: T | None = None, *, namespace: str | None = None) -> Any:
        try:
            return await self.primary.get(key, default, namespace=namespace)
        except CacheError:
            return await self.fallback.get(key, default, namespace=namespace)

    async def set(
        self, key: str, value: Any, *, ttl: float | None = None, namespace: str | None = None
    ) -> None:
        try:
            await self.primary.set(key, value, ttl=ttl, namespace=namespace)
        except CacheError:
            await self.fallback.set(key, value, ttl=ttl, namespace=namespace)

    async def delete(self, key: str, *, namespace: str | None = None) -> bool:
        try:
            return await self.primary.delete(key, namespace=namespace)
        except CacheError:
            return await self.fallback.delete(key, namespace=namespace)

    async def exists(self, key: str, *, namespace: str | None = None) -> bool:
        try:
            return await self.primary.exists(key, namespace=namespace)
        except CacheError:
            return await self.fallback.exists(key, namespace=namespace)

    async def clear(self, *, namespace: str | None = None) -> int:
        try:
            return await self.primary.clear(namespace=namespace)
        except CacheError:
            return await self.fallback.clear(namespace=namespace)

    async def increment(
        self, key: str, amount: int = 1, *, ttl: float | None = None, namespace: str | None = None
    ) -> int:
        try:
            return await self.primary.increment(key, amount, ttl=ttl, namespace=namespace)
        except CacheError:
            return await self.fallback.increment(key, amount, ttl=ttl, namespace=namespace)

    async def ttl(self, key: str, *, namespace: str | None = None) -> float | None:
        try:
            return await self.primary.ttl(key, namespace=namespace)
        except CacheError:
            return await self.fallback.ttl(key, namespace=namespace)

    async def ping(self) -> bool:
        try:
            if await self.primary.ping():
                return True
        except CacheError:
            pass
        return await self.fallback.ping()


class CacheManager:
    """Own named cache stores for an application."""

    def __init__(self, config: CacheConfig) -> None:
        self.config = config
        self._stores: dict[str, CacheStore] = {}
        self._wrappers: dict[str, CacheStore] = {}
        self._started = False

    @classmethod
    def from_config(cls, config: Config) -> CacheManager:
        return cls(CacheConfig.from_config(config))

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> CacheManager:
        return cls(CacheConfig.from_mapping(values))

    def store(self, name: str | None = None) -> CacheStore:
        resolved = self.config.default if name is None else name
        existing = self._wrappers.get(resolved)
        if existing is not None:
            return existing
        primary = self._raw_store(resolved)
        fallback = self.config.fallback
        if fallback and resolved != fallback:
            store: CacheStore = FailoverCache(primary, self._raw_store(fallback))
        else:
            store = primary
        self._wrappers[resolved] = store
        return store

    def _raw_store(self, name: str) -> CacheStore:
        existing = self._stores.get(name)
        if existing is not None:
            return existing
        try:
            settings = self.config.stores[name]
        except KeyError as exc:
            raise CacheError(
                f"Unknown cache store {name!r}; configured: {', '.join(self.config.stores)}"
            ) from exc
        if settings.driver == "memory":
            store: CacheStore = InMemoryCache(settings)
        elif settings.driver == "redis":
            store = RedisCache(settings)
        else:
            store = NullCache(settings)
        self._stores[name] = store
        return store

    def namespace(self, name: str, *, store: str | None = None) -> CacheNamespace:
        return CacheNamespace(self.store(store), name)

    async def start(self) -> None:
        if self._started:
            return
        for name in self.config.stores:
            await self._raw_store(name).start()
        self._started = True

    async def close(self) -> None:
        for store in reversed(list(self._stores.values())):
            await store.close()
        self._stores.clear()
        self._wrappers.clear()
        self._started = False

    async def health(self) -> dict[str, bool]:
        return {name: await self._raw_store(name).ping() for name in self.config.stores}

    def __repr__(self) -> str:
        return f"CacheManager(default={self.config.default!r}, stores={list(self.config.stores)})"

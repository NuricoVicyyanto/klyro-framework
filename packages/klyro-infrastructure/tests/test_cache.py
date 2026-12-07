from __future__ import annotations

import asyncio

import fakeredis.aioredis
import pytest

from klyro_infrastructure import (
    CacheError,
    CacheManager,
    CacheSerializationError,
    InMemoryCache,
    NullCache,
)
from klyro_infrastructure.cache import RedisCache
from klyro_infrastructure.config import CacheStoreConfig


@pytest.fixture
def memory_cache() -> InMemoryCache:
    return InMemoryCache(CacheStoreConfig(driver="memory", prefix="test", default_ttl=1))


async def test_memory_cache_crud_ttl_and_increment(memory_cache: InMemoryCache) -> None:
    await memory_cache.start()
    await memory_cache.set("key", {"value": 1}, ttl=0.05)
    assert await memory_cache.get("key") == {"value": 1}
    assert await memory_cache.exists("key") is True
    assert await memory_cache.ttl("key") is not None
    await asyncio.sleep(0.06)
    assert await memory_cache.get("key", "missing") == "missing"

    assert await memory_cache.increment("counter") == 1
    assert await memory_cache.increment("counter", 2) == 3
    assert await memory_cache.get("counter") == 3


async def test_memory_cache_clear_namespace_and_delete(memory_cache: InMemoryCache) -> None:
    await memory_cache.set("one", 1, namespace="alpha")
    await memory_cache.set("two", 2, namespace="alpha")
    await memory_cache.set("three", 3, namespace="beta")

    assert await memory_cache.clear(namespace="alpha") == 2
    assert await memory_cache.get("one", namespace="alpha") is None
    assert await memory_cache.get("three", namespace="beta") == 3
    assert await memory_cache.delete("three", namespace="beta") is True
    assert await memory_cache.delete("missing") is False


async def test_cache_serialization_and_key_safety(memory_cache: InMemoryCache) -> None:
    with pytest.raises(CacheSerializationError):
        await memory_cache.set("bad", object())
    with pytest.raises(CacheError, match="non-empty"):
        await memory_cache.get("")


async def test_cache_manager_namespaces_and_null_store() -> None:
    manager = CacheManager.from_mapping({"driver": "memory", "prefix": "app"})
    namespace = manager.namespace("users")
    await namespace.set("1", {"name": "Ada"}, ttl=10)
    assert await namespace.get("1") == {"name": "Ada"}
    assert await manager.store().get("1", namespace="users") == {"name": "Ada"}

    null = NullCache(CacheStoreConfig(driver="null"))
    await null.set("key", "value")
    assert await null.get("key", "fallback") == "fallback"
    assert await null.increment("counter") == 0
    assert await null.ping() is True


async def test_redis_cache_contract_with_fake_redis(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = fakeredis.aioredis.FakeRedis(decode_responses=False)

    def fake_from_url(*args: object, **kwargs: object) -> fakeredis.aioredis.FakeRedis:
        return fake

    monkeypatch.setattr("redis.asyncio.from_url", fake_from_url)
    store = RedisCache(CacheStoreConfig(driver="redis", url="redis://localhost/0", prefix="fake"))
    await store.start()
    try:
        await store.set("key", {"value": 1}, ttl=10)
        assert await store.get("key") == {"value": 1}
        assert await store.exists("key") is True
        assert await store.ttl("key") is not None
        assert await store.delete("key") is True
        await store.set("one", 1, namespace="n")
        await store.set("two", 2, namespace="n")
        assert await store.clear(namespace="n") == 2
    finally:
        await store.close()
        await fake.aclose()


async def test_failover_cache_uses_fallback_on_primary_errors() -> None:
    from klyro_infrastructure import CacheStore, CacheStoreConfig, FailoverCache

    class BrokenCache(CacheStore):
        async def start(self) -> None:
            return None

        async def close(self) -> None:
            return None

        async def get(self, key, default=None, *, namespace=None):
            raise CacheError("primary unavailable")

        async def set(self, key, value, *, ttl=None, namespace=None):
            raise CacheError("primary unavailable")

        async def delete(self, key, *, namespace=None):
            raise CacheError("primary unavailable")

        async def exists(self, key, *, namespace=None):
            raise CacheError("primary unavailable")

        async def clear(self, *, namespace=None):
            raise CacheError("primary unavailable")

        async def increment(self, key, amount=1, *, ttl=None, namespace=None):
            raise CacheError("primary unavailable")

        async def ttl(self, key, *, namespace=None):
            raise CacheError("primary unavailable")

        async def ping(self) -> bool:
            return False

    fallback = InMemoryCache(CacheStoreConfig(driver="memory", prefix="fallback"))
    store = FailoverCache(
        BrokenCache(CacheStoreConfig(driver="redis", url="redis://x")),
        fallback,
    )
    await store.start()
    try:
        await store.set("key", {"ok": True}, ttl=10)
        assert await store.get("key") == {"ok": True}
        assert await store.exists("key") is True
        assert await store.ping() is True
        assert await store.clear() == 1
    finally:
        await store.close()

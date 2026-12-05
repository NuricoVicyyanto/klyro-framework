from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import pytest

from klyro import Config, Container
from klyro_infrastructure import (
    CacheStoreConfig,
    Job,
    JobContext,
    JobRegistry,
    QueueConfig,
    QueueManager,
    RedisCache,
    RedisLock,
    S3Storage,
    StorageDiskConfig,
)


@dataclass(slots=True)
class LiveJob(Job):
    value: str

    async def handle(self, context: JobContext) -> None:
        context.container.resolve(LiveState).values.append(self.value)


class LiveState:
    def __init__(self) -> None:
        self.values: list[str] = []


@pytest.mark.skipif(
    not os.getenv("KLYRO_TEST_REDIS_URL"),
    reason="KLYRO_TEST_REDIS_URL is not configured",
)
async def test_redis_cache_live() -> None:
    store = RedisCache(CacheStoreConfig(driver="redis", url=os.environ["KLYRO_TEST_REDIS_URL"]))
    await store.start()
    try:
        await store.set("klyro:test:key", {"ok": True}, ttl=30)
        assert await store.get("klyro:test:key") == {"ok": True}
        assert await store.delete("klyro:test:key") is True
    finally:
        await store.close()


@pytest.mark.skipif(
    not os.getenv("KLYRO_TEST_REDIS_URL"),
    reason="KLYRO_TEST_REDIS_URL is not configured",
)
async def test_redis_lock_live() -> None:
    first = RedisLock(os.environ["KLYRO_TEST_REDIS_URL"], ttl=30)
    second = RedisLock(os.environ["KLYRO_TEST_REDIS_URL"], ttl=30)
    try:
        async with first.acquire("optional-test") as acquired:
            assert acquired is True
            async with second.acquire("optional-test") as blocked:
                assert blocked is False
    finally:
        await first.close()
        await second.close()


@pytest.mark.skipif(
    not os.getenv("KLYRO_TEST_REDIS_URL"),
    reason="KLYRO_TEST_REDIS_URL is not configured",
)
async def test_redis_queue_live() -> None:
    state = LiveState()
    container = Container()
    container.instance(LiveState, state)
    registry = JobRegistry()
    registry.register(LiveJob)
    config = QueueConfig(
        driver="redis",
        url=os.environ["KLYRO_TEST_REDIS_URL"],
        queue="klyro:test:queue",
        poll_interval=0.05,
    )
    manager = QueueManager.from_config(
        Config(
            {
                "queue": {
                    "driver": "redis",
                    "url": config.url,
                    "queue": config.queue,
                    "poll_interval": config.poll_interval,
                }
            }
        ),
        registry=registry,
        container=container,
    )
    await manager.start()
    await manager.dispatch(LiveJob("redis"))
    await manager.work(once=True)
    assert state.values == ["redis"]
    await manager.close()


@pytest.mark.skipif(
    not os.getenv("KLYRO_TEST_S3_BUCKET"),
    reason="KLYRO_TEST_S3_BUCKET is not configured",
)
async def test_s3_storage_live(tmp_path: Path) -> None:
    storage = S3Storage(
        StorageDiskConfig(
            driver="s3",
            bucket=os.environ["KLYRO_TEST_S3_BUCKET"],
            region=os.getenv("KLYRO_TEST_S3_REGION"),
            endpoint_url=os.getenv("KLYRO_TEST_S3_ENDPOINT_URL"),
            access_key=os.getenv("KLYRO_TEST_S3_ACCESS_KEY"),
            secret_key=os.getenv("KLYRO_TEST_S3_SECRET_KEY"),
        )
    )
    await storage.start()
    key = f"klyro-test/{uuid4().hex}.txt"
    try:
        await storage.put(key, b"hello")
        assert await storage.get(key) == b"hello"
        assert await storage.exists(key) is True
        assert await storage.url(key)
        assert await storage.delete(key) is True
    finally:
        await storage.close()

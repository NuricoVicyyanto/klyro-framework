from __future__ import annotations

from pathlib import Path

from klyro import Application, Request
from klyro_infrastructure import (
    CacheManager,
    EventDispatcher,
    HealthRegistry,
    InfrastructureServiceProvider,
    Metrics,
    QueueManager,
    ScheduleRegistry,
    SchedulerRunner,
    StorageManager,
)


async def test_infrastructure_provider_lifecycle_and_request_middleware(tmp_path: Path) -> None:
    app = Application(
        config={
            "app": {"name": "infra-test"},
            "cache": {
                "default": "default",
                "stores": {"default": {"driver": "memory", "prefix": "test"}},
            },
            "queue": {"driver": "memory", "queue": "default", "poll_interval": "0.01"},
            "storage": {
                "default": "local",
                "disks": {
                    "local": {
                        "driver": "local",
                        "root": str(tmp_path / "storage"),
                    }
                },
            },
            "scheduler": {"timezone": "UTC", "lock_driver": "memory"},
            "observability": {
                "metrics_enabled": "true",
                "request_middleware": "true",
            },
        }
    )
    app.register_provider(InfrastructureServiceProvider)

    @app.get("/ok")
    async def ok() -> dict[str, bool]:
        return {"ok": True}

    await app.start()
    try:
        cache = app.container.resolve(CacheManager)
        storage = app.container.resolve(StorageManager)
        queue = app.container.resolve(QueueManager)
        events = app.container.resolve(EventDispatcher)
        schedules = app.container.resolve(ScheduleRegistry)
        scheduler = app.container.resolve(SchedulerRunner)
        metrics = app.container.resolve(Metrics)
        health = app.container.resolve(HealthRegistry)

        assert isinstance(cache, CacheManager)
        assert isinstance(storage, StorageManager)
        assert isinstance(queue, QueueManager)
        assert isinstance(events, EventDispatcher)
        assert isinstance(schedules, ScheduleRegistry)
        assert isinstance(scheduler, SchedulerRunner)
        assert len(schedules.tasks) == 0
        assert metrics.snapshot() is not None

        await cache.store().set("key", "value", ttl=10)
        assert await cache.store().get("key") == "value"
        await storage.disk().put("hello.txt", b"hello")
        assert await storage.disk().get("hello.txt") == b"hello"

        report = await health.check()
        assert report.healthy is True
        assert {result.name for result in report.results} == {"cache", "storage", "queue"}

        response = await app.handle_request(
            Request(method="GET", path="/ok", headers={"x-request-id": "request-1"})
        )
        assert response.status_code == 200
        assert response.headers["x-request-id"] == "request-1"

        diagnostics = app.providers[0].diagnostics()
        assert diagnostics["cache"]["default"] == "default"
        assert diagnostics["queue"]["driver"] == "memory"
        assert "secret" not in repr(diagnostics).lower()
    finally:
        await app.shutdown()

    assert queue.backend._closed is True
    assert cache._started is False

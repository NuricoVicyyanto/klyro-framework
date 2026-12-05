from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest

from klyro_infrastructure import (
    InMemoryLock,
    InMemoryMetrics,
    SchedulerConfig,
    ScheduleRegistry,
    SchedulerError,
    SchedulerRunner,
)


async def test_schedule_registry_and_triggers() -> None:
    registry = ScheduleRegistry()
    registry.interval("interval", lambda: None, seconds=10)
    registry.daily("daily", lambda: None, hour=2, minute=30, timezone="UTC")
    registry.weekly("weekly", lambda: None, day_of_week="mon", hour=1)
    registry.monthly("monthly", lambda: None, day=1, hour=3)

    assert [task.name for task in registry.tasks] == [
        "interval",
        "daily",
        "weekly",
        "monthly",
    ]
    for task in registry.tasks:
        assert task.next_run(datetime.now(UTC)) is not None

    with pytest.raises(SchedulerError, match="already registered"):
        registry.interval("interval", lambda: None, seconds=1)
    with pytest.raises(SchedulerError, match="positive interval"):
        registry.interval("bad", lambda: None)
    with pytest.raises(SchedulerError, match="timezone"):
        registry.daily("bad-tz", lambda: None, timezone="Not/AZone")
    with pytest.raises(SchedulerError, match="Unknown schedule"):
        registry.get("missing")


async def test_runner_success_failure_timeout_and_metrics() -> None:
    registry = ScheduleRegistry()
    state = {"ran": 0, "failed": 0}

    async def succeed() -> None:
        state["ran"] += 1

    async def fail() -> None:
        state["failed"] += 1
        raise RuntimeError("scheduled failure")

    async def slow() -> None:
        await asyncio.sleep(0.05)

    registry.interval("success", succeed, seconds=100)
    registry.interval("failure", fail, seconds=100)
    registry.interval("timeout", slow, seconds=100, timeout=0.01)
    metrics = InMemoryMetrics()
    errors: list[str] = []
    runner = SchedulerRunner(
        registry,
        config=SchedulerConfig(lock_driver="memory"),
        metrics=metrics,
        error_handler=lambda name, exc: errors.append(name),
    )

    assert await runner.trigger("success") is True
    assert await runner.trigger("failure") is False
    assert await runner.trigger("timeout") is False
    assert state == {"ran": 1, "failed": 1}
    assert errors == ["failure", "timeout"]
    snapshot = metrics.snapshot()
    assert any(point.name == "scheduler.runs" for point in snapshot.counters)


async def test_lock_prevents_overlap() -> None:
    registry = ScheduleRegistry()
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow() -> None:
        started.set()
        await release.wait()

    registry.interval("slow", slow, seconds=100)
    runner = SchedulerRunner(registry, config=SchedulerConfig(lock_driver="memory"))
    first = asyncio.create_task(runner.trigger("slow"))
    await asyncio.wait_for(started.wait(), timeout=1)
    assert await runner.trigger("slow") is False
    release.set()
    assert await asyncio.wait_for(first, timeout=1) is True


async def test_in_memory_lock_excludes_concurrent_holders() -> None:
    lock = InMemoryLock()
    acquired = asyncio.Event()
    release = asyncio.Event()

    async def hold() -> None:
        async with lock.acquire("key") as result:
            assert result is True
            acquired.set()
            await release.wait()

    task = asyncio.create_task(hold())
    await acquired.wait()
    async with lock.acquire("key") as result:
        assert result is False
    release.set()
    await task
    await lock.close()


async def test_scheduler_runtime_starts_and_stops() -> None:
    registry = ScheduleRegistry()
    fired = asyncio.Event()

    async def task() -> None:
        fired.set()

    registry.interval("runtime", task, seconds=0.02)
    runner = SchedulerRunner(registry, config=SchedulerConfig(timezone="UTC"))
    stop = asyncio.Event()
    serve = asyncio.create_task(runner.serve(stop_event=stop))
    await asyncio.wait_for(fired.wait(), timeout=2)
    stop.set()
    await asyncio.wait_for(serve, timeout=2)

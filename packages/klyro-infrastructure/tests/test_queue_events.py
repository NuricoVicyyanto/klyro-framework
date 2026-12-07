from __future__ import annotations

import asyncio
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from klyro import Container
from klyro_infrastructure import (
    DispatchResult,
    Event,
    EventDispatcher,
    InMemoryQueue,
    Job,
    JobError,
    JobRegistry,
    QueueConfig,
    QueuedListenerJob,
    QueueError,
    QueueManager,
    Subscriber,
    discover_listeners,
    discover_subscribers,
)


class JobState:
    def __init__(self) -> None:
        self.results: list[int] = []
        self.attempts: list[int] = []
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.finished = False


@dataclass(slots=True)
class RecordJob(Job):
    value: int

    async def handle(self, context: object) -> None:
        from klyro_infrastructure import JobContext

        assert isinstance(context, JobContext)
        context.container.resolve(JobState).results.append(self.value)


@dataclass(slots=True)
class FlakyJob(Job):
    max_attempts = 3

    async def handle(self, context: object) -> None:
        from klyro_infrastructure import JobContext

        assert isinstance(context, JobContext)
        state = context.container.resolve(JobState)
        state.attempts.append(context.attempt)
        if context.attempt < 3:
            raise RuntimeError("not yet")


@dataclass(slots=True)
class AlwaysFailJob(Job):
    max_attempts = 2

    async def handle(self, context: object) -> None:
        raise RuntimeError("always")


@dataclass(slots=True)
class TimeoutJob(Job):
    max_attempts = 1
    timeout = 0.01

    async def handle(self, context: object) -> None:
        await asyncio.sleep(0.05)


@dataclass(slots=True)
class BadPayloadJob(Job):
    value: object = field(default_factory=object)

    async def handle(self, context: object) -> None:
        return None


@dataclass(slots=True)
class SlowJob(Job):
    async def handle(self, context: object) -> None:
        from klyro_infrastructure import JobContext

        assert isinstance(context, JobContext)
        state = context.container.resolve(JobState)
        state.started.set()
        await state.release.wait()
        state.finished = True


def _queue() -> tuple[QueueManager, JobRegistry, JobState]:
    state = JobState()
    container = Container()
    container.instance(JobState, state)
    registry = JobRegistry()
    for job_type in (RecordJob, FlakyJob, AlwaysFailJob, TimeoutJob, BadPayloadJob, SlowJob):
        registry.register(job_type)
    config = QueueConfig(driver="memory", retry_delay=0, poll_interval=0.01)
    manager = QueueManager(
        config,
        InMemoryQueue(config),
        registry=registry,
        container=container,
    )
    return manager, registry, state


async def test_dispatch_and_worker_success() -> None:
    manager, _, state = _queue()
    await manager.dispatch(RecordJob(1))
    await manager.dispatch(RecordJob(2))
    await manager.work(once=True)
    await manager.work(once=True)
    assert state.results == [1, 2]
    await manager.close()


async def test_retry_policy_and_failed_job_inspection() -> None:
    manager, _, state = _queue()
    await manager.dispatch(FlakyJob())
    for _ in range(3):
        await manager.work(once=True)
    assert state.attempts == [1, 2, 3]
    assert await manager.failed() == ()

    await manager.dispatch(AlwaysFailJob())
    for _ in range(2):
        await manager.work(once=True)
    failed = await manager.failed()
    assert len(failed) == 1
    assert failed[0].attempts == 2
    retried_id = await manager.retry_failed(failed[0].id)
    assert retried_id
    assert await manager.failed() == ()
    await manager.close()


async def test_timeout_delay_and_stop_lifecycle() -> None:
    manager, _, state = _queue()
    await manager.dispatch(TimeoutJob())
    await manager.work(once=True)
    failed = await manager.failed()
    assert failed
    assert "JobTimeoutError" in failed[0].error

    await manager.dispatch(RecordJob(9), delay=0.05)
    assert await manager.size() == 1
    await manager.work(once=True)
    assert state.results == []
    await asyncio.sleep(0.06)
    await manager.work(once=True)
    assert state.results == [9]

    stop = asyncio.Event()
    await manager.dispatch(SlowJob())
    task = asyncio.create_task(manager.work(stop_event=stop))
    await asyncio.wait_for(state.started.wait(), timeout=1)
    stop.set()
    state.release.set()
    await asyncio.wait_for(task, timeout=2)
    assert state.finished is True
    await manager.close()


async def test_unregistered_and_unsafe_jobs_are_rejected() -> None:
    manager, registry, _ = _queue()
    registry._jobs.clear()
    with pytest.raises(JobError, match="not registered"):
        await manager.dispatch(RecordJob(1))

    manager2, _, _ = _queue()
    with pytest.raises(JobError, match="JSON"):
        await manager2.dispatch(BadPayloadJob())
    await manager.close()
    await manager2.close()
    with pytest.raises(QueueError, match="closed"):
        await manager.dispatch(RecordJob(1))


@dataclass(frozen=True, slots=True)
class UserCreated(Event):
    name: str


class EventState:
    def __init__(self) -> None:
        self.calls: list[str] = []


class UserSubscriber(Subscriber):
    def __init__(self, state: EventState) -> None:
        self.state = state

    def subscribe(self, dispatcher: EventDispatcher) -> None:
        dispatcher.register(UserCreated, lambda event: self.state.calls.append("subscriber"))


async def test_event_dispatch_priority_errors_and_subscribers() -> None:
    state = EventState()
    dispatcher = EventDispatcher()
    dispatcher.register(
        UserCreated,
        lambda event: state.calls.append(f"low:{event.name}"),
        priority=1,
    )
    dispatcher.register(
        UserCreated,
        lambda event: state.calls.append(f"high:{event.name}"),
        priority=10,
    )
    dispatcher.subscribe(UserSubscriber(state))

    result = await dispatcher.dispatch(UserCreated("Ada"))

    assert result.executed == 3
    assert state.calls[0].startswith("high:")
    assert "subscriber" in state.calls

    def fail(event: object) -> None:
        raise RuntimeError("listener failure")

    dispatcher.register(UserCreated, fail, name="failure-listener")
    result = await dispatcher.dispatch(UserCreated("Grace"))
    assert isinstance(result, DispatchResult)
    assert len(result.errors) == 1
    assert result.errors[0].__class__ is RuntimeError


async def test_queued_listener_executes_through_queue() -> None:
    manager, registry, _ = _queue()
    registry.register(QueuedListenerJob)
    container = Container()
    dispatcher = EventDispatcher(queue=manager)
    calls: list[str] = []
    dispatcher.register(
        UserCreated,
        lambda event: calls.append(event.name),
        queued=True,
    )
    container.instance(EventDispatcher, dispatcher)
    manager.container = container

    result = await dispatcher.dispatch(UserCreated("Ada"))
    assert result.queued == 1
    await manager.work(once=True)
    assert calls == ["Ada"]
    await manager.close()


async def test_event_and_subscriber_discovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = tmp_path / "discoverable_events"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "listeners.py").write_text(
        "from dataclasses import dataclass\n"
        "from klyro_infrastructure import Event, Subscriber, listener\n\n"
        "@dataclass(frozen=True)\n"
        "class Ping(Event):\n"
        "    value: str = 'pong'\n\n"
        "@listener(Ping, priority=3)\n"
        "def on_ping(event):\n"
        "    return event.value\n\n"
        "class PingSubscriber(Subscriber):\n"
        "    def subscribe(self, dispatcher):\n"
        "        dispatcher.register(Ping, on_ping, priority=3)\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        specs = discover_listeners("discoverable_events")
        subscribers = discover_subscribers("discoverable_events")
        assert len(specs) == 1
        assert specs[0].priority == 3
        assert [item.__name__ for item in subscribers] == ["PingSubscriber"]

        dispatcher = EventDispatcher()
        assert dispatcher.discover("discoverable_events") == 1
        ping_module = __import__("discoverable_events.listeners", fromlist=["Ping"])
        result = await dispatcher.dispatch(ping_module.Ping())
        assert result.executed == 1
    finally:
        for name in list(sys.modules):
            if name == "discoverable_events" or name.startswith("discoverable_events."):
                del sys.modules[name]


class ConcurrencyState:
    def __init__(self) -> None:
        self.active = 0
        self.maximum = 0
        self.completed = 0


@dataclass(slots=True)
class ConcurrentJob(Job):
    async def handle(self, context: object) -> None:
        from klyro_infrastructure import JobContext

        assert isinstance(context, JobContext)
        state = context.container.resolve(ConcurrencyState)
        state.active += 1
        state.maximum = max(state.maximum, state.active)
        await asyncio.sleep(0.02)
        state.active -= 1
        state.completed += 1


async def test_idempotency_deduplicates_enqueue() -> None:
    manager, _, state = _queue()
    first = await manager.dispatch(RecordJob(1), idempotency_key="same-key")
    second = await manager.dispatch(RecordJob(2), idempotency_key="same-key")

    assert first == second
    assert await manager.size() == 1
    await manager.work(once=True)
    assert state.results == [1]
    await manager.close()


async def test_bounded_worker_concurrency_and_graceful_stop() -> None:
    state = ConcurrencyState()
    container = Container()
    container.instance(ConcurrencyState, state)
    registry = JobRegistry()
    registry.register(ConcurrentJob)
    config = QueueConfig(
        driver="memory",
        worker_concurrency=3,
        poll_interval=0.001,
    )
    manager = QueueManager(
        config,
        InMemoryQueue(config),
        registry=registry,
        container=container,
    )
    for _ in range(6):
        await manager.dispatch(ConcurrentJob())
    stop = asyncio.Event()
    worker = asyncio.create_task(manager.work(stop_event=stop))
    for _ in range(200):
        if state.completed == 6:
            break
        await asyncio.sleep(0.005)
    stop.set()
    await asyncio.wait_for(worker, timeout=2)
    assert state.completed == 6
    assert state.maximum <= 3
    assert state.maximum >= 2
    await manager.close()


async def test_queue_backpressure_rejects_new_work_when_full() -> None:
    container = Container()
    container.instance(ConcurrencyState, ConcurrencyState())
    registry = JobRegistry()
    registry.register(ConcurrentJob)
    config = QueueConfig(driver="memory", max_queue_size=1, poll_interval=0.001)
    manager = QueueManager(
        config,
        InMemoryQueue(config),
        registry=registry,
        container=container,
    )
    try:
        first = await manager.dispatch(ConcurrentJob(), idempotency_key="dedupe-under-pressure")
        with pytest.raises(QueueError, match="is full"):
            await manager.dispatch(ConcurrentJob())
        duplicate = await manager.dispatch(ConcurrentJob(), idempotency_key="dedupe-under-pressure")
        with pytest.raises(QueueError, match="is full"):
            await manager.dispatch(ConcurrentJob(), idempotency_key="new-key-under-pressure")
        assert duplicate == first
        assert await manager.size() == 1
    finally:
        await manager.close()

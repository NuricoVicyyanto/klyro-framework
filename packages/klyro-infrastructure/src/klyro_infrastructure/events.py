from __future__ import annotations

import asyncio
import importlib
import inspect
import logging
import pkgutil
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from types import ModuleType
from typing import Any, cast

from klyro_infrastructure.exceptions import InfrastructureError
from klyro_infrastructure.queue import Job, JobContext, QueueManager

__all__ = [
    "DispatchResult",
    "Event",
    "EventDispatcher",
    "EventError",
    "ListenerSpec",
    "QueuedListenerJob",
    "Subscriber",
    "discover_listeners",
    "discover_subscribers",
    "listener",
]

logger = logging.getLogger("klyro.events")
Listener = Callable[[Any], Any | Awaitable[Any]]


class EventError(InfrastructureError):
    """Raised for event serialization, discovery, or listener failures."""


@dataclass(frozen=True, slots=True)
class DispatchResult:
    executed: int
    queued: int
    errors: tuple[Exception, ...]


class Event:
    """Base event. Concrete events used with queued listeners should be dataclasses."""

    @classmethod
    def event_key(cls) -> str:
        return f"{cls.__module__}.{cls.__qualname__}"

    def to_payload(self) -> dict[str, Any]:
        try:
            return asdict(cast(Any, self))
        except TypeError as exc:
            raise EventError("Queued events must be dataclass instances") from exc

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> Event:
        try:
            return cls(**payload)
        except TypeError as exc:
            raise EventError(f"Invalid event payload for {cls.__name__}") from exc


@dataclass(slots=True)
class ListenerSpec:
    event_type: type[Any]
    listener: Listener
    key: str
    queued: bool = False
    priority: int = 0


@dataclass(slots=True)
class QueuedListenerJob(Job):
    event_key: str
    listener_key: str
    event_payload: dict[str, Any]

    async def handle(self, context: JobContext) -> None:
        dispatcher = context.container.resolve(EventDispatcher)
        await dispatcher.run_queued_listener(
            self.event_key,
            self.listener_key,
            self.event_payload,
        )


class Subscriber(ABC):
    """Register one or more listeners against a dispatcher."""

    @abstractmethod
    def subscribe(self, dispatcher: EventDispatcher) -> None: ...


def _listener_key(callback: Listener) -> str:
    qualname = getattr(callback, "__qualname__", type(callback).__name__)
    key = f"{callback.__module__}.{qualname}"
    if getattr(callback, "__name__", "") == "<lambda>":
        code = getattr(callback, "__code__", None)
        if code is not None:
            key = f"{key}:{code.co_firstlineno}"
    return key


def listener(
    event_type: type[Any],
    *,
    queued: bool = False,
    priority: int = 0,
    name: str | None = None,
) -> Callable[[Listener], Listener]:
    """Mark a function for listener discovery."""

    def decorator(function: Listener) -> Listener:
        function.__klyro_listener__ = {  # type: ignore[attr-defined]
            "event_type": event_type,
            "queued": queued,
            "priority": priority,
            "name": name,
        }
        return function

    return decorator


class EventDispatcher:
    """Instance-local async event dispatcher."""

    def __init__(
        self,
        *,
        queue: QueueManager | None = None,
        raise_errors: bool = False,
        error_handler: Callable[[Event, Exception], Any] | None = None,
    ) -> None:
        self._queue = queue
        self.raise_errors = raise_errors
        self.error_handler = error_handler
        self._listeners: list[ListenerSpec] = []
        self._registrations: dict[tuple[type[Any], str], ListenerSpec] = {}
        self._listeners_by_key: dict[str, Listener] = {}
        self._event_types: dict[str, type[Event]] = {}

    def register(
        self,
        event_type: type[Any],
        callback: Listener,
        *,
        queued: bool = False,
        priority: int = 0,
        name: str | None = None,
    ) -> ListenerSpec:
        if not isinstance(event_type, type):
            raise EventError("Listener event type must be a class")
        if not callable(callback):
            raise EventError("Listener must be callable")
        key = name or _listener_key(callback)
        existing = self._listeners_by_key.get(key)
        if existing is not None and existing is not callback:
            raise EventError(f"Listener key is already registered: {key!r}")
        duplicate_key = (event_type, key)
        if duplicate_key in self._registrations:
            raise EventError(f"Listener {key!r} is already registered for {event_type.__name__}")
        spec = ListenerSpec(
            event_type=event_type,
            listener=callback,
            key=key,
            queued=queued,
            priority=priority,
        )
        self._listeners.append(spec)
        self._registrations[duplicate_key] = spec
        self._listeners_by_key[key] = callback
        if issubclass(event_type, Event):
            self._event_types[event_type.event_key()] = event_type
        return spec

    def subscribe(self, subscriber: Subscriber) -> None:
        subscriber.subscribe(self)

    def discover(self, package: str | ModuleType) -> int:
        count = 0
        for spec in discover_listeners(package):
            self.register(
                spec.event_type,
                spec.listener,
                queued=spec.queued,
                priority=spec.priority,
                name=spec.key,
            )
            count += 1
        return count

    def discover_subscribers(self, package: str | ModuleType) -> int:
        count = 0
        for subscriber_type in discover_subscribers(package):
            self.subscribe(subscriber_type())
            count += 1
        return count

    def _matching(self, event: Event) -> list[ListenerSpec]:
        matching = [spec for spec in self._listeners if isinstance(event, spec.event_type)]
        matching.sort(key=lambda spec: (-spec.priority, self._listeners.index(spec)))
        return matching

    async def dispatch(self, event: Event) -> DispatchResult:
        executed = 0
        queued = 0
        errors: list[Exception] = []
        for spec in self._matching(event):
            try:
                if spec.queued:
                    if self._queue is None:
                        raise EventError("Queued listeners require an EventDispatcher queue")
                    payload = event.to_payload()
                    await self._queue.dispatch(
                        QueuedListenerJob(
                            event_key=event.event_key(),
                            listener_key=spec.key,
                            event_payload=payload,
                        )
                    )
                    queued += 1
                else:
                    await self._invoke(spec.listener, event)
                    executed += 1
            except Exception as exc:
                errors.append(exc)
                await self._handle_error(event, exc)
        if errors and self.raise_errors:
            raise EventError(f"{len(errors)} event listener(s) failed") from errors[0]
        return DispatchResult(executed=executed, queued=queued, errors=tuple(errors))

    async def run_queued_listener(
        self,
        event_key: str,
        listener_key: str,
        payload: dict[str, Any],
    ) -> Any:
        event_type = self._event_types.get(event_key)
        if event_type is None:
            raise EventError(f"Unknown queued event type: {event_key!r}")
        callback = self._listeners_by_key.get(listener_key)
        if callback is None:
            raise EventError(f"Unknown queued listener: {listener_key!r}")
        event = event_type.from_payload(payload)
        return await self._invoke(callback, event)

    async def _invoke(self, callback: Listener, event: Event) -> Any:
        if inspect.iscoroutinefunction(callback):
            return await callback(event)
        result = await asyncio.to_thread(callback, event)
        if inspect.isawaitable(result):
            return await result
        return result

    async def _handle_error(self, event: Event, error: Exception) -> None:
        logger.error(
            "Event listener failed for %s: %s",
            type(event).__name__,
            type(error).__name__,
        )
        if self.error_handler is None:
            return
        try:
            result = self.error_handler(event, error)
            if inspect.isawaitable(result):
                await result
        except Exception:
            logger.exception("Event error handler failed")

    @property
    def listener_count(self) -> int:
        return len(self._listeners)


def _module_listeners(module: ModuleType) -> list[ListenerSpec]:
    found: list[ListenerSpec] = []
    for _, value in sorted(vars(module).items()):
        marker = getattr(value, "__klyro_listener__", None)
        if not callable(value) or not isinstance(marker, dict):
            continue
        event_type = marker.get("event_type")
        if not isinstance(event_type, type):
            continue
        key = marker.get("name") or _listener_key(value)
        found.append(
            ListenerSpec(
                event_type=event_type,
                listener=value,
                key=key,
                queued=bool(marker.get("queued", False)),
                priority=int(marker.get("priority", 0)),
            )
        )
    return found


def discover_listeners(package: str | ModuleType) -> tuple[ListenerSpec, ...]:
    try:
        module = importlib.import_module(package) if isinstance(package, str) else package
        if not hasattr(module, "__path__"):
            raise EventError(f"Listener discovery target is not a package: {module.__name__}")
        discovered: list[ListenerSpec] = []
        seen: set[tuple[int, str]] = set()
        for info in sorted(
            pkgutil.walk_packages(module.__path__, prefix=f"{module.__name__}."),
            key=lambda item: item.name,
        ):
            if info.name.rsplit(".", 1)[-1].startswith("_"):
                continue
            listener_module = importlib.import_module(info.name)
            for spec in _module_listeners(listener_module):
                marker = (id(spec.listener), spec.key)
                if marker not in seen:
                    seen.add(marker)
                    discovered.append(spec)
        return tuple(sorted(discovered, key=lambda spec: (spec.key, spec.event_type.__name__)))
    except EventError:
        raise
    except Exception as exc:
        raise EventError(f"Listener discovery failed: {type(exc).__name__}: {exc}") from exc


def discover_subscribers(package: str | ModuleType) -> tuple[type[Subscriber], ...]:
    try:
        module = importlib.import_module(package) if isinstance(package, str) else package
        if not hasattr(module, "__path__"):
            raise EventError(f"Subscriber discovery target is not a package: {module.__name__}")
        found: dict[type[Subscriber], None] = {}
        for info in sorted(
            pkgutil.walk_packages(module.__path__, prefix=f"{module.__name__}."),
            key=lambda item: item.name,
        ):
            subscriber_module = importlib.import_module(info.name)
            for _, value in sorted(vars(subscriber_module).items()):
                if (
                    inspect.isclass(value)
                    and value is not Subscriber
                    and issubclass(value, Subscriber)
                    and not inspect.isabstract(value)
                    and value.__module__ == subscriber_module.__name__
                ):
                    found.setdefault(value, None)
        return tuple(sorted(found, key=lambda item: f"{item.__module__}.{item.__qualname__}"))
    except EventError:
        raise
    except Exception as exc:
        raise EventError(f"Subscriber discovery failed: {type(exc).__name__}: {exc}") from exc

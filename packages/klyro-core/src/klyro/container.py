from __future__ import annotations

import inspect
import types
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, TypeVar, Union, cast, get_args, get_origin, get_type_hints

from klyro.exceptions import (
    CircularDependencyError,
    ContainerError,
    ContainerResolutionError,
)

__all__ = ["Container", "Lifetime"]

T = TypeVar("T")
Abstract = type[Any] | str
Factory = Callable[..., Any]

_UNSET = object()


class Lifetime(StrEnum):
    """Supported service lifetimes."""

    SINGLETON = "singleton"
    TRANSIENT = "transient"


@dataclass(slots=True)
class _Binding:
    lifetime: Lifetime
    factory: Factory
    instance: Any = _UNSET
    existing_instance: bool = False
    resolved: bool = field(default=False)


def _normalize_abstract(abstract: Abstract) -> Abstract:
    if isinstance(abstract, str):
        if not abstract.strip():
            raise ContainerError("Service keys must be non-empty strings")
        return abstract
    if isinstance(abstract, type):
        return abstract
    raise ContainerError(f"Service keys must be types or strings, got {type(abstract).__name__}")


def _union_member(annotation: Any) -> Any:
    """Unwrap ``X | None`` and ``Optional[X]`` annotations to ``X``."""
    origin = get_origin(annotation)
    if origin is Union or origin is types.UnionType:
        args = list(get_args(annotation))
        non_none = [arg for arg in args if arg is not type(None)]
        if len(non_none) == 1 and type(None) in args:
            return non_none[0]
    return annotation


class Container:
    """A per-application dependency injection container."""

    __slots__ = (
        "_bindings",
        "_close_hooks",
        "_closed",
        "_created_singletons",
        "_overrides",
        "_resolving",
    )

    def __init__(self) -> None:
        self._bindings: dict[Abstract, _Binding] = {}
        self._created_singletons: list[Any] = []
        self._close_hooks: list[Callable[[], None]] = []
        self._overrides: list[tuple[Abstract, _Binding | None]] = []
        self._resolving: list[Abstract] = []
        self._closed = False

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def bind(self, abstract: Abstract, concrete: Factory | None = None) -> None:
        """Register a transient binding.

        When ``concrete`` is omitted, ``abstract`` must be a class and is bound
        to itself. A singleton is not cached; every resolution constructs a new
        object.
        """
        self._register(abstract, concrete, Lifetime.TRANSIENT)

    def singleton(self, abstract: Abstract, concrete: Factory | None = None) -> None:
        """Register a lazily-created singleton binding."""
        self._register(abstract, concrete, Lifetime.SINGLETON)

    def instance(self, abstract: Abstract, value: T) -> None:
        """Register an already-created object.

        Externally-created instances are owned by the caller and are not closed
        automatically by :meth:`close`; register a close hook if needed.
        """
        self._ensure_open()
        key = _normalize_abstract(abstract)
        self._bindings[key] = _Binding(
            lifetime=Lifetime.SINGLETON,
            factory=lambda: value,
            instance=value,
            existing_instance=True,
            resolved=True,
        )

    def _register(
        self,
        abstract: Abstract,
        concrete: Factory | None,
        lifetime: Lifetime,
    ) -> None:
        self._ensure_open()
        key = _normalize_abstract(abstract)
        if concrete is None:
            if isinstance(key, str):
                raise ContainerError(
                    f"A concrete implementation is required for string key {key!r}"
                )
            concrete = key
        if not callable(concrete):
            raise ContainerError(
                f"Concrete implementation for {key!r} must be callable, got "
                f"{type(concrete).__name__}"
            )
        self._bindings[key] = _Binding(lifetime=lifetime, factory=concrete)

    def has(self, abstract: Abstract) -> bool:
        """Return whether an explicit binding exists for ``abstract``."""
        return _normalize_abstract(abstract) in self._bindings

    @property
    def binding_keys(self) -> tuple[str, ...]:
        """Human-readable binding names for diagnostics; no values are exposed."""
        names: list[str] = []
        for key in self._bindings:
            if isinstance(key, str):
                names.append(key)
            else:
                module = getattr(key, "__module__", "")
                qualname = getattr(key, "__qualname__", key)
                names.append(f"{module}.{qualname}")
        return tuple(sorted(names))

    def override(self, abstract: Abstract, value: T) -> None:
        """Temporarily replace one binding with an instance."""
        self._ensure_open()
        key = _normalize_abstract(abstract)
        previous = self._bindings.get(key)
        self._overrides.append((key, previous))
        self.instance(key, value)

    def restore_override(self) -> None:
        """Restore the most recent :meth:`override`."""
        if not self._overrides:
            return
        key, previous = self._overrides.pop()
        if previous is None:
            self._bindings.pop(key, None)
        else:
            self._bindings[key] = previous

    def clear_overrides(self) -> None:
        """Restore every active override."""
        while self._overrides:
            self.restore_override()

    @contextmanager
    def override_context(self, abstract: Abstract, value: T) -> Iterator[Container]:
        """Context manager for a temporary dependency override."""
        self.override(abstract, value)
        try:
            yield self
        finally:
            self.restore_override()

    # ------------------------------------------------------------------
    # Resolution
    # ------------------------------------------------------------------

    def resolve(self, abstract: type[T] | str) -> T:
        """Resolve a registered service or auto-wire a concrete class.

        Raises:
            ContainerResolutionError: If no binding exists and the type cannot
                be auto-wired.
            CircularDependencyError: If constructor dependencies form a cycle.
            ContainerError: If the container has been closed.
        """
        self._ensure_open()
        key = _normalize_abstract(abstract)
        binding = self._bindings.get(key)
        if binding is not None:
            return cast(T, self._resolve_binding(key, binding))
        if isinstance(key, type):
            return cast(T, self._autowire(key))
        raise ContainerResolutionError(f"No binding registered for {key!r}")

    def _resolve_binding(self, key: Abstract, binding: _Binding) -> Any:
        if binding.existing_instance:
            return binding.instance
        if binding.lifetime is Lifetime.SINGLETON and binding.resolved:
            return binding.instance

        self._push(key)
        try:
            value = self._construct(binding.factory)
        finally:
            self._resolving.pop()

        if binding.lifetime is Lifetime.SINGLETON:
            binding.instance = value
            binding.resolved = True
            close = getattr(value, "close", None)
            if callable(close):
                self._created_singletons.append(value)
        return value

    def _autowire(self, concrete: type[Any]) -> Any:
        if not self._can_autowire(concrete):
            raise ContainerResolutionError(
                f"Cannot auto-wire {concrete!r}; register a binding or provide a default"
            )
        self._push(concrete)
        try:
            return self._construct(concrete)
        finally:
            self._resolving.pop()

    def _construct(self, factory: Factory) -> Any:
        target: Callable[..., Any]
        if inspect.isclass(factory):
            if factory.__init__ is object.__init__:
                return factory()
            init = factory.__init__
            signature = inspect.signature(init)
            hints = self._hints(init)
            parameters = list(signature.parameters.values())[1:]  # drop self
            target = factory
        else:
            target = factory
            try:
                signature = inspect.signature(target)
            except (TypeError, ValueError) as exc:
                raise ContainerResolutionError(
                    f"Cannot inspect factory {factory!r}: {exc}"
                ) from exc
            hints = self._hints(target)
            parameters = list(signature.parameters.values())

        kwargs: dict[str, Any] = {}
        for parameter in parameters:
            if parameter.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
                continue
            resolved = self._resolve_parameter(factory, parameter, hints)
            if resolved is not _UNSET:
                kwargs[parameter.name] = resolved

        try:
            value = target(**kwargs)
        except Exception as exc:
            if isinstance(exc, ContainerError):
                raise
            raise ContainerResolutionError(
                f"Failed to construct {factory!r}: {type(exc).__name__}: {exc}"
            ) from exc
        if inspect.isawaitable(value):
            close_awaitable = getattr(value, "close", None)
            if callable(close_awaitable):
                close_awaitable()
            raise ContainerResolutionError(
                f"Factory {factory!r} returned an awaitable; async factories are not supported"
            )
        return value

    def _resolve_parameter(
        self,
        factory: Factory,
        parameter: inspect.Parameter,
        hints: Mapping[str, Any],
    ) -> Any:
        annotation = hints.get(parameter.name, parameter.annotation)
        if annotation is inspect.Parameter.empty:
            if parameter.default is not inspect.Parameter.empty:
                return parameter.default
            raise ContainerResolutionError(
                f"Cannot resolve parameter {parameter.name!r} of {factory!r}: "
                "missing type annotation and default"
            )

        annotation = _union_member(annotation)
        default = parameter.default
        key = _normalize_abstract(annotation) if isinstance(annotation, (type, str)) else None
        if key is None:
            if default is not inspect.Parameter.empty:
                return default
            raise ContainerResolutionError(
                f"Cannot resolve parameter {parameter.name!r} of {factory!r}: "
                f"unsupported annotation {annotation!r}"
            )

        if key in self._bindings:
            return self.resolve(key)
        if isinstance(key, type) and self._can_autowire(key):
            return self._autowire(key)
        if default is not inspect.Parameter.empty:
            return default
        raise ContainerResolutionError(
            f"Cannot resolve parameter {parameter.name!r} of {factory!r}: "
            f"{annotation!r} has no binding and cannot be auto-wired"
        )

    @staticmethod
    def _hints(target: Callable[..., Any]) -> Mapping[str, Any]:
        try:
            return cast(Mapping[str, Any], get_type_hints(target))
        except (NameError, TypeError) as exc:
            raise ContainerResolutionError(
                f"Cannot resolve type annotations for {target!r}: {exc}"
            ) from exc

    @staticmethod
    def _can_autowire(concrete: Any) -> bool:
        if not inspect.isclass(concrete):
            return False
        if concrete.__module__ == "builtins":
            return False
        if inspect.isabstract(concrete):
            return False
        if getattr(concrete, "_is_protocol", False):
            return False
        return not getattr(concrete, "_is_namedtuple", False)

    def _push(self, key: Abstract) -> None:
        if key in self._resolving:
            chain = " -> ".join(self._describe(entry) for entry in [*self._resolving, key])
            raise CircularDependencyError(f"Circular dependency detected: {chain}")
        self._resolving.append(key)

    @staticmethod
    def _describe(key: Abstract) -> str:
        if isinstance(key, str):
            return key
        return f"{key.__module__}.{key.__qualname__}"

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def on_close(self, hook: Callable[[], None]) -> None:
        """Register a cleanup hook, run in LIFO order by :meth:`close`."""
        self._ensure_open()
        if not callable(hook):
            raise TypeError("Close hooks must be callable")
        self._close_hooks.append(hook)

    def close(self) -> None:
        """Close the container and release framework-created singletons.

        Hooks run in reverse registration order, followed by ``close()`` on
        lazily-created singleton objects in reverse creation order. Every hook
        is attempted even if an earlier one fails; the first error is re-raised
        as a :class:`ContainerError` after cleanup. The operation is idempotent.
        """
        if self._closed:
            return
        self._closed = True
        errors: list[BaseException] = []

        for hook in reversed(self._close_hooks):
            try:
                hook()
            except Exception as exc:
                errors.append(exc)
        self._close_hooks.clear()

        seen: set[int] = set()
        for value in reversed(self._created_singletons):
            if id(value) in seen:
                continue
            seen.add(id(value))
            close = getattr(value, "close", None)
            if not callable(close):
                continue
            try:
                close()
            except Exception as exc:
                errors.append(exc)
        self._created_singletons.clear()
        self._bindings.clear()

        if errors:
            raise ContainerError(
                f"Container cleanup failed with {len(errors)} error(s): {errors[0]}"
            ) from errors[0]

    def _ensure_open(self) -> None:
        if self._closed:
            raise ContainerError("Container is closed and can no longer be used")

    @property
    def is_closed(self) -> bool:
        """Whether :meth:`close` has been called."""
        return self._closed

    def __repr__(self) -> str:
        return f"Container(bindings={len(self._bindings)}, closed={self._closed})"

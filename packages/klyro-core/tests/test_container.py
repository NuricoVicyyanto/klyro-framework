from __future__ import annotations

from abc import ABC, abstractmethod

import pytest

from klyro import (
    CircularDependencyError,
    Config,
    Container,
    ContainerError,
    ContainerResolutionError,
)


class Clock:
    pass


class Repository:
    def __init__(self, clock: Clock) -> None:
        self.clock = clock


class Service:
    def __init__(self, repository: Repository) -> None:
        self.repository = repository


class RetryPolicy:
    def __init__(self, attempts: int = 3) -> None:
        self.attempts = attempts


class MissingAnnotation:
    def __init__(self, dependency) -> None:  # type: ignore[no-untyped-def]
        self.dependency = dependency


class OptionalDependency:
    def __init__(self, clock: Clock | None = None) -> None:
        self.clock = clock


class First:
    def __init__(self, second: Second) -> None:
        self.second = second


class Second:
    def __init__(self, first: First) -> None:
        self.first = first


class AbstractContract(ABC):
    @abstractmethod
    def value(self) -> str: ...


class ConcreteContract(AbstractContract):
    def value(self) -> str:
        return "concrete"


class Closeable:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


def test_transient_bindings_create_new_instances() -> None:
    container = Container()
    container.bind(Repository)

    first = container.resolve(Repository)
    second = container.resolve(Repository)

    assert isinstance(first, Repository)
    assert isinstance(first.clock, Clock)
    assert first is not second


def test_unregistered_concrete_classes_are_auto_wired() -> None:
    container = Container()

    service = container.resolve(Service)

    assert isinstance(service, Service)
    assert isinstance(service.repository, Repository)
    assert isinstance(service.repository.clock, Clock)


def test_singletons_are_created_lazily_once() -> None:
    container = Container()
    container.singleton(Repository)

    first = container.resolve(Repository)
    second = container.resolve(Repository)

    assert first is second


def test_existing_instances_are_returned() -> None:
    container = Container()
    clock = Clock()
    container.instance(Clock, clock)

    assert container.resolve(Clock) is clock


def test_string_keys_and_factory_injection() -> None:
    def build_service(repository: Repository) -> Service:
        return Service(repository)

    container = Container()
    container.bind("service", build_service)

    service = container.resolve("service")

    assert isinstance(service, Service)
    assert isinstance(service.repository, Repository)


def test_interface_binding_resolves_concrete_implementation() -> None:
    container = Container()
    container.bind(AbstractContract, ConcreteContract)

    service = container.resolve(AbstractContract)

    assert isinstance(service, ConcreteContract)
    assert service.value() == "concrete"


def test_default_values_are_used_for_unresolvable_primitives() -> None:
    container = Container()

    policy = container.resolve(RetryPolicy)

    assert policy.attempts == 3


def test_optional_dependencies_are_unwrapped() -> None:
    container = Container()

    optional = container.resolve(OptionalDependency)

    assert isinstance(optional.clock, Clock)


def test_missing_primitive_dependency_raises() -> None:
    class NeedsString:
        def __init__(self, value: str) -> None:
            self.value = value

    container = Container()

    with pytest.raises(ContainerResolutionError, match="value"):
        container.resolve(NeedsString)


def test_missing_annotation_raises() -> None:
    container = Container()

    with pytest.raises(ContainerResolutionError, match="missing type annotation"):
        container.resolve(MissingAnnotation)


def test_circular_dependencies_raise() -> None:
    container = Container()

    with pytest.raises(CircularDependencyError, match="Circular dependency"):
        container.resolve(First)


def test_abstract_class_without_binding_raises() -> None:
    container = Container()

    with pytest.raises(ContainerResolutionError, match="auto-wire"):
        container.resolve(AbstractContract)


def test_unknown_string_key_raises() -> None:
    container = Container()

    with pytest.raises(ContainerResolutionError, match="No binding"):
        container.resolve("missing")


def test_binding_validation() -> None:
    container = Container()

    with pytest.raises(ContainerError, match="non-empty"):
        container.bind("")
    with pytest.raises(ContainerError, match="concrete implementation"):
        container.bind("service")
    with pytest.raises(ContainerError, match="callable"):
        container.bind(Clock, "not callable")  # type: ignore[arg-type]
    with pytest.raises(ContainerError, match="types or strings"):
        container.bind(42)  # type: ignore[arg-type]


def test_has_reports_explicit_bindings_only() -> None:
    container = Container()
    container.bind(Clock)

    assert container.has(Clock) is True
    assert container.has(Repository) is False


def test_rebinding_replaces_the_previous_registration() -> None:
    container = Container()
    container.singleton(Clock)
    first = container.resolve(Clock)
    container.bind(Clock)

    second = container.resolve(Clock)

    assert first is not second


def test_factory_errors_are_wrapped() -> None:
    def broken() -> Clock:
        raise RuntimeError("boom")

    container = Container()
    container.bind(Clock, broken)

    with pytest.raises(ContainerResolutionError, match="boom"):
        container.resolve(Clock)


def test_async_factories_are_rejected() -> None:
    async def build() -> Clock:
        return Clock()

    container = Container()
    container.bind(Clock, build)

    with pytest.raises(ContainerResolutionError, match="async factories"):
        container.resolve(Clock)


def test_close_hooks_run_lifo_and_container_is_idempotent() -> None:
    calls: list[str] = []
    container = Container()
    container.on_close(lambda: calls.append("first"))
    container.on_close(lambda: calls.append("second"))

    container.close()
    container.close()

    assert calls == ["second", "first"]
    assert container.is_closed is True
    with pytest.raises(ContainerError, match="closed"):
        container.resolve(Clock)


def test_lazily_created_singletons_are_closed_but_external_instances_are_not() -> None:
    container = Container()
    container.singleton(Closeable)
    managed = container.resolve(Closeable)
    external = Closeable()
    container.instance("external", external)

    container.close()

    assert managed.closed is True
    assert external.closed is False


def test_close_attempts_all_cleanup_before_raising() -> None:
    calls: list[str] = []
    container = Container()

    def failing_hook() -> None:
        calls.append("failing")
        raise RuntimeError("cleanup failed")

    container.on_close(failing_hook)
    container.on_close(lambda: calls.append("recorded"))

    with pytest.raises(ContainerError, match="cleanup failed"):
        container.close()

    assert calls == ["recorded", "failing"]


def test_application_services_are_registered_by_application() -> None:
    from klyro import Application

    app = Application(config={"app": {"name": "Klyro"}})

    assert app.container.resolve(Container) is app.container
    assert app.container.resolve(Config) is app.config
    assert app.container.resolve(Application) is app


def test_lifetime_values_are_stable() -> None:
    from klyro import Lifetime

    assert Lifetime.SINGLETON.value == "singleton"
    assert Lifetime.TRANSIENT.value == "transient"

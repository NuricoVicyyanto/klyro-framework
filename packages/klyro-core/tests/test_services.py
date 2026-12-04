from __future__ import annotations

import pytest

from klyro import Application, Lifetime, Service


class GreetingService(Service):
    pass


class TransientService(Service):
    pass


class ServiceContract:
    def value(self) -> str:
        return "contract"


class ServiceImplementation(ServiceContract):
    def value(self) -> str:
        return "implementation"


def test_services_are_registered_through_the_existing_container() -> None:
    app = Application()
    app.register_service(GreetingService)
    app.register_service(TransientService, lifetime=Lifetime.TRANSIENT)
    app.register_service(ServiceContract, ServiceImplementation)

    first_greeting = app.container.resolve(GreetingService)
    second_greeting = app.container.resolve(GreetingService)
    first_transient = app.container.resolve(TransientService)
    second_transient = app.container.resolve(TransientService)
    implementation = app.container.resolve(ServiceContract)

    assert isinstance(first_greeting, Service)
    assert first_greeting is second_greeting
    assert first_transient is not second_transient
    assert isinstance(implementation, ServiceImplementation)
    assert implementation.value() == "implementation"


def test_unsupported_service_lifetime_is_rejected() -> None:
    app = Application()

    with pytest.raises(TypeError, match="Unsupported service lifetime"):
        app.register_service(GreetingService, lifetime="singleton")  # type: ignore[arg-type]

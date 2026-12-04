from __future__ import annotations

import sys
from pathlib import Path

import pytest

from klyro import (
    Application,
    KlyroError,
    ProviderDependencyError,
    ProviderError,
    ProviderRegistrationError,
    ServiceProvider,
    discover_providers,
)

EVENTS: list[str] = []


@pytest.fixture(autouse=True)
def clear_events() -> None:
    EVENTS.clear()


class BaseProvider(ServiceProvider):
    def register(self) -> None:
        EVENTS.append("register:base")

    def boot(self) -> None:
        EVENTS.append("boot:base")


class DependentProvider(ServiceProvider):
    dependencies = (BaseProvider,)

    def register(self) -> None:
        EVENTS.append("register:dependent")

    def boot(self) -> None:
        EVENTS.append("boot:dependent")


class AsyncBootProvider(ServiceProvider):
    async def boot(self) -> None:
        EVENTS.append("boot:async")


class AsyncRegisterProvider(ServiceProvider):
    async def register(self) -> None:  # type: ignore[override]
        EVENTS.append("register:async")


class FailingRegisterProvider(ServiceProvider):
    def register(self) -> None:
        raise RuntimeError("register failed")


class FailingBootProvider(ServiceProvider):
    def boot(self) -> None:
        raise RuntimeError("boot failed")


class FirstCycleProvider(ServiceProvider):
    dependencies = ()


class SecondCycleProvider(ServiceProvider):
    dependencies = (FirstCycleProvider,)


FirstCycleProvider.dependencies = (SecondCycleProvider,)


class InvalidDependencyProvider(ServiceProvider):
    dependencies = ("invalid",)  # type: ignore[assignment]


class ListDependencyProvider(ServiceProvider):
    dependencies = [BaseProvider]  # type: ignore[assignment]  # noqa: RUF012


class RegisteringProvider(ServiceProvider):
    def register(self) -> None:
        self.app.register_service(ProviderService)


class ProviderService:
    pass


def test_register_runs_immediately_and_boot_is_deferred() -> None:
    app = Application()

    provider = app.register_provider(RegisteringProvider)

    assert isinstance(provider, RegisteringProvider)
    assert app.providers == (provider,)
    assert isinstance(app.container.resolve(ProviderService), ProviderService)


async def test_boot_runs_once_after_startup_hooks() -> None:
    events: list[str] = []
    app = Application()

    @app.on_startup
    async def startup() -> None:
        events.append("startup")

    provider = app.register_provider(BaseProvider)
    assert provider.app is app

    await app.start()
    await app.start()
    await app.boot_providers()

    assert events == ["startup"]
    assert EVENTS == ["register:base", "boot:base"]


async def test_provider_dependencies_are_registered_and_booted_first() -> None:
    app = Application()

    registered = app.register_providers(DependentProvider, BaseProvider)

    assert [type(provider) for provider in registered] == [BaseProvider, DependentProvider]
    assert EVENTS == ["register:base", "register:dependent"]

    await app.start()

    assert EVENTS == [
        "register:base",
        "register:dependent",
        "boot:base",
        "boot:dependent",
    ]


async def test_async_boot_is_supported() -> None:
    app = Application()
    app.register_provider(AsyncBootProvider)

    await app.start()

    assert EVENTS == ["boot:async"]


def test_async_register_is_rejected() -> None:
    app = Application()

    with pytest.raises(ProviderError, match="must be synchronous"):
        app.register_provider(AsyncRegisterProvider)


def test_missing_dependency_is_rejected_before_registration() -> None:
    app = Application()

    with pytest.raises(ProviderDependencyError, match="not registered"):
        app.register_provider(DependentProvider)

    assert EVENTS == []
    assert app.providers == ()


def test_provider_cycles_are_rejected() -> None:
    app = Application()

    with pytest.raises(ProviderDependencyError, match="Circular provider dependency"):
        app.register_providers(FirstCycleProvider, SecondCycleProvider)


def test_invalid_dependency_declarations_are_rejected() -> None:
    app = Application()

    with pytest.raises(ProviderDependencyError, match="must be a tuple"):
        app.register_provider(ListDependencyProvider)
    with pytest.raises(ProviderDependencyError, match="invalid dependency"):
        app.register_provider(InvalidDependencyProvider)


def test_duplicate_provider_registration_is_rejected() -> None:
    app = Application()
    app.register_provider(BaseProvider)

    with pytest.raises(ProviderRegistrationError, match="already registered"):
        app.register_provider(BaseProvider)
    with pytest.raises(ProviderRegistrationError, match="this batch"):
        app.register_providers(DependentProvider, DependentProvider)


def test_provider_instances_must_belong_to_the_application() -> None:
    first = Application()
    second = Application()
    provider = BaseProvider(first)

    with pytest.raises(ProviderRegistrationError, match="different application"):
        second.register_provider(provider)


def test_invalid_provider_types_are_rejected() -> None:
    app = Application()

    with pytest.raises(ProviderRegistrationError, match="not a ServiceProvider"):
        app.register_provider(object)  # type: ignore[arg-type]
    with pytest.raises(ProviderRegistrationError, match="classes or instances"):
        app.register_provider("provider")  # type: ignore[arg-type]


def test_registration_after_boot_or_shutdown_is_rejected() -> None:
    app = Application()
    app.register_provider(BaseProvider)

    import asyncio

    asyncio.run(app.boot_providers())
    with pytest.raises(ProviderRegistrationError, match="after they have booted"):
        app.register_provider(DependentProvider)

    stopped = Application()
    stopped.register_service(ProviderService)
    asyncio.run(stopped.start())
    asyncio.run(stopped.shutdown())
    with pytest.raises(ProviderRegistrationError, match="shut down"):
        stopped.register_provider(BaseProvider)


def test_register_and_boot_failures_are_wrapped() -> None:
    app = Application()

    with pytest.raises(ProviderError, match="failed to register") as register_error:
        app.register_provider(FailingRegisterProvider)
    assert isinstance(register_error.value.__cause__, RuntimeError)

    boot_app = Application()
    boot_app.register_provider(FailingBootProvider)
    with pytest.raises(ProviderError, match="failed to boot"):
        import asyncio

        asyncio.run(boot_app.start())


async def test_boot_failure_cleans_up_application() -> None:
    events: list[str] = []
    app = Application()
    app.container.on_close(lambda: events.append("container"))
    app.register_provider(FailingBootProvider)

    @app.on_shutdown
    async def shutdown() -> None:
        events.append("shutdown")

    with pytest.raises(ProviderError, match="failed to boot"):
        await app.start()

    assert events == ["shutdown", "container"]
    with pytest.raises(KlyroError):
        app.register_provider(BaseProvider)


def test_provider_discovery_is_deterministic_and_skips_imported_classes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "shared_providers.py").write_text(
        "from klyro import ServiceProvider\n\nclass SharedProvider(ServiceProvider):\n    pass\n",
        encoding="utf-8",
    )
    package = tmp_path / "discoverable_providers"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "alpha.py").write_text(
        "from klyro import ServiceProvider\n"
        "from shared_providers import SharedProvider\n\n"
        "class AlphaProvider(ServiceProvider):\n"
        "    pass\n\n"
        "class ZetaProvider(ServiceProvider):\n"
        "    pass\n",
        encoding="utf-8",
    )
    (package / "beta.py").write_text(
        "from klyro import ServiceProvider\n\nclass BetaProvider(ServiceProvider):\n    pass\n",
        encoding="utf-8",
    )
    nested = package / "nested"
    nested.mkdir()
    (nested / "__init__.py").write_text("", encoding="utf-8")
    (nested / "gamma.py").write_text(
        "from klyro import ServiceProvider\n\nclass GammaProvider(ServiceProvider):\n    pass\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        discovered = discover_providers("discoverable_providers")
        recursive = discover_providers("discoverable_providers", recursive=True)
    finally:
        for name in list(sys.modules):
            if name == "discoverable_providers" or name.startswith("discoverable_providers."):
                del sys.modules[name]
            if name == "shared_providers":
                del sys.modules[name]

    assert [provider.__name__ for provider in discovered] == [
        "AlphaProvider",
        "ZetaProvider",
        "BetaProvider",
    ]
    assert [provider.__name__ for provider in recursive] == [
        "AlphaProvider",
        "ZetaProvider",
        "BetaProvider",
        "GammaProvider",
    ]


def test_provider_discovery_errors_are_explicit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = tmp_path / "broken_providers"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "broken.py").write_text("raise RuntimeError('import failure')\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        with pytest.raises(ProviderError, match="import failure"):
            discover_providers("broken_providers")
    finally:
        for name in list(sys.modules):
            if name == "broken_providers" or name.startswith("broken_providers."):
                del sys.modules[name]

    with pytest.raises(ProviderError, match="not a package"):
        discover_providers("pathlib")

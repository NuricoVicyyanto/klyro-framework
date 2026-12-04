from __future__ import annotations

import importlib
import inspect
import pkgutil
from collections.abc import Mapping
from types import ModuleType
from typing import TYPE_CHECKING, Any, ClassVar

from klyro.exceptions import ProviderDependencyError, ProviderError

if TYPE_CHECKING:
    from klyro.application import Application
    from klyro.config import Config
    from klyro.container import Container

__all__ = ["ServiceProvider", "discover_providers", "order_providers"]


class ServiceProvider:
    """A unit of service registration and application boot logic.

    ``register`` runs synchronously when the provider is registered.
    ``boot`` may be synchronous or asynchronous and runs once during
    ``Application.start()`` after startup hooks.

    Providers declare ordering requirements through ``dependencies``:

    .. code-block:: python

        class AppServiceProvider(ServiceProvider):
            dependencies = (DatabaseServiceProvider,)

            def register(self) -> None:
                self.container.singleton(MyService)

    Dependencies must be registered before or together with the provider.
    """

    dependencies: ClassVar[tuple[type[ServiceProvider], ...]] = ()

    __slots__ = ("app",)

    def __init__(self, app: Application) -> None:
        self.app = app

    @property
    def container(self) -> Container:
        """The application dependency container."""
        return self.app.container

    @property
    def config(self) -> Config:
        """The application configuration."""
        return self.app.config

    def register(self) -> Any:
        """Bind services. Runs immediately and synchronously; returns ``None``."""
        return None

    def boot(self) -> Any:
        """Run application bootstrap logic after every provider registers."""
        return None


def _provider_name(provider: type[ServiceProvider]) -> str:
    return f"{provider.__module__}.{provider.__qualname__}"


def order_providers(
    providers: Mapping[type[ServiceProvider], ServiceProvider],
) -> tuple[ServiceProvider, ...]:
    """Return provider instances in deterministic dependency-first order.

    Ties preserve the mapping's insertion order. Missing or cyclic dependencies
    raise :class:`ProviderDependencyError`.
    """
    ordered: list[ServiceProvider] = []
    state: dict[type[ServiceProvider], int] = {}
    stack: list[type[ServiceProvider]] = []

    def visit(provider_type: type[ServiceProvider]) -> None:
        current_state = state.get(provider_type, 0)
        if current_state == 2:
            return
        if current_state == 1:
            cycle_start = stack.index(provider_type)
            cycle = [*stack[cycle_start:], provider_type]
            chain = " -> ".join(_provider_name(item) for item in cycle)
            raise ProviderDependencyError(f"Circular provider dependency: {chain}")

        provider = providers.get(provider_type)
        if provider is None:
            raise ProviderDependencyError(
                f"Provider {_provider_name(provider_type)} is not registered"
            )

        state[provider_type] = 1
        stack.append(provider_type)
        dependencies = provider_type.dependencies
        if not isinstance(dependencies, tuple):
            raise ProviderDependencyError(
                f"Dependencies of {_provider_name(provider_type)} must be a tuple"
            )
        for dependency in dependencies:
            if not inspect.isclass(dependency) or not issubclass(dependency, ServiceProvider):
                raise ProviderDependencyError(
                    f"{_provider_name(provider_type)} has an invalid dependency: {dependency!r}"
                )
            visit(dependency)
        stack.pop()
        state[provider_type] = 2
        ordered.append(provider)

    for provider_type in providers:
        visit(provider_type)
    return tuple(ordered)


def _module_providers(module: ModuleType) -> list[type[ServiceProvider]]:
    found: list[type[ServiceProvider]] = []
    for _, value in sorted(vars(module).items()):
        if (
            inspect.isclass(value)
            and value is not ServiceProvider
            and issubclass(value, ServiceProvider)
            and value.__module__ == module.__name__
            and not inspect.isabstract(value)
        ):
            found.append(value)
    return found


def discover_providers(
    package: str | ModuleType,
    *,
    recursive: bool = False,
) -> tuple[type[ServiceProvider], ...]:
    """Discover provider classes defined in a package's modules.

    Only classes defined directly in each imported module are returned;
    imported base classes and helper classes are ignored. Results are sorted by
    module and class name for deterministic registration.
    """
    module = importlib.import_module(package) if isinstance(package, str) else package
    if not hasattr(module, "__path__"):
        raise ProviderError(f"Provider discovery target is not a package: {module.__name__}")

    discovered: dict[type[ServiceProvider], None] = {}
    try:
        infos = (
            pkgutil.walk_packages(module.__path__, prefix=f"{module.__name__}.")
            if recursive
            else pkgutil.iter_modules(module.__path__, prefix=f"{module.__name__}.")
        )
        for info in sorted(infos, key=lambda item: item.name):
            if info.name.rsplit(".", 1)[-1].startswith("_"):
                continue
            provider_module = importlib.import_module(info.name)
            for provider_type in _module_providers(provider_module):
                discovered.setdefault(provider_type, None)
    except ProviderError:
        raise
    except Exception as exc:
        raise ProviderError(
            f"Provider discovery failed in {module.__name__}: {type(exc).__name__}: {exc}"
        ) from exc

    return tuple(
        sorted(
            discovered,
            key=lambda provider: (_provider_name(provider), provider.__qualname__),
        )
    )

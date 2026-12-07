# Service Providers

Service providers package service registration and application boot logic. They
use the application's existing dependency container.

## Defining a provider

```python
from klyro import ServiceProvider


class AppServiceProvider(ServiceProvider):
    def register(self) -> None:
        self.app.register_service(GreetingService)

    def boot(self) -> None:
        """Runs once after all providers have registered."""
```

`self.app`, `self.container`, and `self.config` are available.

- `register()` runs immediately when the provider is registered and must be
  synchronous.
- `boot()` runs once during `Application.start()`, after startup hooks and
  before requests are served. It may be synchronous or asynchronous.
- An async `register()` is rejected with `ProviderError`.

## Registration

```python
app.register_provider(AppServiceProvider)
app.register_providers(DatabaseProvider, AppServiceProvider)
```

Every provider class may be registered once. Duplicate classes raise
`ProviderRegistrationError`. Provider instances passed directly must belong to
the same application.

Registration after providers have booted, or after the application has shut
down, is rejected.

## Dependencies and ordering

```python
class AppServiceProvider(ServiceProvider):
    dependencies = (DatabaseProvider,)
```

Dependencies are provider classes and must be registered before or in the same
registration call. Registration and boot are topological: dependencies run
first, and ties preserve registration order.

- Missing dependencies raise `ProviderDependencyError`.
- Dependency cycles raise `ProviderDependencyError` with the cycle chain.
- `dependencies` must be a tuple.

`Application.providers` returns registered instances. `Application.boot_providers()`
is idempotent and is called by `Application.start()`.

## Discovery

```python
from klyro import discover_providers

providers = discover_providers("app.providers")
app.register_providers(*providers)
```

Discovery imports package modules, collects classes defined directly in each
module, ignores imported classes, and returns a module/class-sorted tuple.
Subpackages are scanned only with `recursive=True`.

The generated application uses discovery from `app/providers` at bootstrap.

## Lifecycle

```
app.register_providers(...)   -> register() in dependency order
Application.start()           -> startup hooks, then boot() in dependency order
Application.shutdown()        -> existing shutdown hooks and container cleanup
```

Klyro v0.9.0 does not add a provider-specific shutdown method. Providers that
own resources can register `app.on_shutdown(...)` or container close hooks in
`register()`/`boot()`. `InfrastructureServiceProvider` uses this to start cache,
queue, and storage resources during `boot()` and close them on shutdown.

## Limitations

- Registration is synchronous.
- Registration is not transactional; a failing `register()` surfaces a
  `ProviderError` and startup should not continue.
- Discovery imports every provider module in the target package, so modules must
  be import-safe.

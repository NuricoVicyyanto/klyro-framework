# Plugins and Extension Points

Klyro has no separate plugin runtime. Extensions use the same public contracts as
application code. This keeps initialization predictable and avoids a second
dependency or middleware system.

## Supported extension points

### Service providers

Package registration, boot ordering, and shutdown are the primary extension
mechanism.

```python
from klyro import ServiceProvider


class MetricsProvider(ServiceProvider):
    def register(self) -> None:
        self.app.container.instance(MetricsClient, MetricsClient(self.config))

    async def boot(self) -> None:
        await self.app.container.resolve(MetricsClient).connect()
```

### Middleware

Implement `async def handle(request, call_next) -> Response` or an async callable.
Middleware is instance-local and ordered explicitly.

### Custom adapters

Subclass the documented adapter contracts:

- `CacheStore`
- `QueueBackend`
- `StorageDriver`
- `SessionStore`
- `TokenStore`
- `PasswordResetStore`
- `RateLimiter`
- `AuthorizationStore`
- `UserProvider`
- `Tracer`
- `ErrorReporter`

### CLI commands

Register a Click command in an isolated `CommandRegistry`:

```python
from klyro_cli.main import build_cli
from klyro_cli.registry import CommandRegistry

cli = build_cli(CommandRegistry([my_command]))
```

### Generators and templates

The project skeleton is packaged with `klyro-cli`. Applications can add their own
generators around the documented `klyro_cli.generators` helpers rather than
modifying framework templates.

## Rules

- Do not add a second DI container, router, test runner, or middleware protocol.
- Keep optional dependencies optional; import them lazily.
- Close resources on application shutdown.
- Do not store request/session state in singleton providers.
- Document any public extension contract you add.

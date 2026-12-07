# Dependency Injection

Klyro uses one instance-local container. There is no second DI system.

```python
from klyro import Application, Lifetime

app = Application()
app.register_service(EmailService)  # singleton
app.register_service(ReportService, lifetime=Lifetime.TRANSIENT)
service = app.container.resolve(EmailService)
```

## Constructor injection

```python
class EmailService:
    def __init__(self, config: Config) -> None:
        self.config = config


app.register_service(EmailService)
```

The container resolves constructor annotations recursively and reports missing
bindings or circular dependencies with explicit errors.

## Registration

- `container.instance(Type, value)` binds an existing object.
- `container.singleton(Type, factory=None)` binds one lazily created instance.
- `container.bind(Type, factory=None)` creates a new instance per resolution.
- `Application.register_service(...)` delegates to the container.

## Overrides in tests

```python
from klyro_testing import override_dependency

with override_dependency(app, EmailService, FakeEmailService()):
    ...
```

Overrides restore previous bindings.

## Lifecycle

Singletons are closed when the application shuts down if they expose a supported
close hook. Database sessions and request state must never be stored in
singletons. See [Testing](../testing/index.md) and
[Providers](../framework/providers.md).

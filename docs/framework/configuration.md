# Configuration

Klyro configuration is immutable, namespaced, and loaded explicitly. There are
no hidden global configuration objects.

## Config modules

Every `config/*.py` module defines a namespace matching its file stem:

```python
# config/app.py
CONFIG = {
    "name": os.getenv("APP_NAME", "Klyro"),
    "debug": os.getenv("APP_DEBUG", "false"),
}

ENVIRONMENTS = {
    "testing": {"debug": "true"},
    "production": {"debug": "false"},
}
```

This produces `app.name`, `app.debug`, and `app.env` if defined.

Private files (`_*.py`), `__init__.py`, and non-Python files are ignored. File
names must be valid Python identifiers.

## Loading

```python
from klyro import ConfigurationLoader, Environment

environment = Environment(env_file=".env")
environment.apply_to_environ()

config = ConfigurationLoader(
    "config",
    environment=environment,
    required={"app.name": str, "server.port": str},
).load()
```

- `environment=` selects the profile used for `ENVIRONMENTS` overlays.
- `profile=` is an alternative when no `Environment` instance is needed.
- `required=` validates dotted keys and their runtime types.
- Each loader instance caches one `Config`; call `clear_cache()` to reload.
  `cache=False` disables caching.
- Modules are loaded deterministically by file stem.
- Modules are executed without registering long-lived module names in
  `sys.modules`, avoiding cross-project import collisions.

Configuration modules that read `os.getenv` require the environment to be
applied explicitly. The generated bootstrap does this before loading config.

## Access

```python
config.get("app.name")
config["app.name"]
config.get_str("app.name")
config.get_int("server.port")
config.get_bool("app.debug")
config.get_float("metrics.ratio")
config.namespace("app")
config.validate({"app.name": str})
```

Lookups return defensive copies. Invalid types raise `ConfigurationError`.

## Environment overlays

`ENVIRONMENTS` is deep-merged into a namespace before all namespaces are
combined:

```python
CONFIG = {"debug": "false", "features": {"beta": "false"}}
ENVIRONMENTS = {
    "testing": {"debug": "true"},
    "production": {"features": {"beta": "false"}},
}
```

Overlay values have the same types as base values. Validate coercion explicitly
with typed getters.

## Secrets

```python
password = config.get_secret("database.password")
if password is not None:
    raw = password.reveal()
```

Secret-named keys (`password`, `secret`, `token`, `api_key`, `private_key`,
`credential`, and similar) are masked by `Config.__repr__` and
`Config.redacted()`. Do not log raw config dictionaries when they contain
secrets.

## Cache and validation

`ConfigurationLoader` caches per instance, not globally. This keeps independent
applications and tests isolated. Required configuration is checked after the
environment overlay is applied.

## Database configuration

Database connections are configured in `config/database.py` and documented in
[database.md](../database/index.md).

## Infrastructure configuration

Infrastructure namespaces are loaded from `config/cache.py`, `config/queue.py`,
`config/storage.py`, `config/scheduler.py`, and `config/observability.py`. They
are validated by Pydantic models in `klyro_infrastructure.config` when
`InfrastructureServiceProvider` is created. Invalid drivers, timezones, limits,
or lock settings fail startup with an explicit `InfrastructureError`.

See [infrastructure.md](../infrastructure/index.md) for every namespace and its defaults.

## Security configuration

`config/security.py` defines authentication, session, token, password-reset,
CSRF, CORS, rate-limit, trusted-host/proxy, and security-header settings. It is
validated by `klyro_security.config.SecurityConfig`. Invalid cookie, CORS, Redis,
or store settings fail startup explicitly. Production forces secure session
cookies regardless of the development default.

See [authentication.md](../security/authentication.md), [authorization.md](../security/authorization.md),
and [web-security.md](../security/web-security.md).

## View and asset configuration

`config/view.py` configures template directories, auto-reload, compiled-template
caching, autoescaping, extensions, and the optional default layout.
`config/assets.py` configures the static URL prefix, public/source/build
directories, manifest, cache lifetime, and optional Vite manifest/dev server.

Invalid view or asset settings fail provider startup with a
`ViewConfigurationError`.

`config/vite.py` configures optional Vite development/production asset resolution.

See [views.md](../frontend/views.md), [assets.md](../frontend/assets.md), [vite.md](../frontend/vite.md), and
[forms.md](../frontend/forms.md).

## Related guides

- [Environment](environment.md)
- [Service providers](providers.md)
- [Infrastructure](../infrastructure/index.md)
- [Authentication](../security/authentication.md)
- [Authorization](../security/authorization.md)
- [Web security](../security/web-security.md)
- [Views](../frontend/views.md)
- [Static assets](../frontend/assets.md)
- [Forms and flash](../frontend/forms.md)
- [Vite](../frontend/vite.md)
- [HTMX and Alpine](../frontend/htmx-alpine.md)
- [API resources, pagination, OpenAPI](../api/index.md)

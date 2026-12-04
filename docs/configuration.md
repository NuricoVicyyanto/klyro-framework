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
[database.md](database.md).

## Related guides

- [Environment](environment.md)
- [Service providers](providers.md)

# Configuration

Configuration is namespaced by file stem under `config/`.

```python
# config/app.py
CONFIG = {"name": "my-app", "debug": False}
ENVIRONMENTS = {"testing": {"debug": True}}
```

```python
app.config.get_str("app.name")
app.config.get_bool("app.debug", False)
app.config.namespace("app").get_str("name")
```

## Environment precedence

1. Process environment
2. `.env.{profile}`
3. `.env`

`APP_ENV`/`KLYRO_ENV` selects `development`, `testing`, or `production`.
Production forces debug off.

## Secrets

- Load secrets from the environment or a secret manager.
- Do not commit `.env` or real credentials.
- Secret-named values are masked in repr and diagnostics.
- Use `app.config.get_secret("app.key").reveal()` only where the raw value is
  required.

## Validation

```bash
klyro config:check
klyro config:check --strict
klyro doctor --production
```

Strict checks cover environment, debug, application key, CSRF, rate limits,
trusted hosts, CORS, cookie flags, shared-state warnings, database, storage, and
observability. They exit non-zero on critical errors and never print secrets.

See [Environment](../framework/environment.md),
[Configuration reference](../framework/configuration.md), and
[Production](../production/index.md).

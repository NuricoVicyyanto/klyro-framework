# Environment

Klyro keeps environment loading explicit and layered.

## Profiles

Supported profiles:

- `development`
- `testing`
- `production`

The profile is selected from `KLYRO_ENV`, then `APP_ENV` in the process
environment, then the base `.env` file, and defaults to `development`.

## Layered env files

```python
from klyro import Environment

environment = Environment(env_file=".env")
environment.apply_to_environ()
```

Precedence (highest first):

1. Process environment values.
2. `.env.{profile}` next to the base file.
3. Base `.env`.

`Environment` does not mutate `os.environ` automatically. Call
`apply_to_environ()` when config modules use `os.getenv`. Existing process
values win unless `override=True` is passed explicitly.

`klyro serve` performs this loading before importing the application, and the
generated bootstrap repeats it explicitly.

## Access

```python
environment.profile
environment.is_development
environment.is_testing
environment.is_production

environment.get("APP_NAME")
environment.get_str("APP_NAME", "Klyro")
environment.get_int("APP_PORT", 8000)
environment.get_bool("APP_DEBUG", False)
environment.require("APP_NAME")
```

Missing required values and invalid types raise `ConfigurationError`.

## Secrets

```python
token = environment.get_secret("API_TOKEN")
required = environment.require_secret("API_TOKEN")
required.reveal()
```

`Secret` masks itself in `str` and `repr`. `Environment.redacted()` masks
secret-named variables, and `Environment.__repr__` never prints values.

## `.env.example`

Generated projects include a safe `.env.example` with empty credentials. Copy it
to `.env` locally. `.env` is ignored by git; never commit real credentials.

## Database environment

Generated projects use `DATABASE_URL` and `DB_*` variables for database
configuration. See [database.md](../database/index.md) and
[database-compatibility.md](../database/compatibility.md).

## Production safety

When an `Environment` with the production profile is passed to `Application`,
`app.debug` is forced to `False`, even if configuration or an explicit debug
argument requests otherwise. Unhandled exceptions log server-side and return:

```json
{"detail": "Internal Server Error"}
```

## Testing

Pass an explicit mapping for deterministic tests:

```python
environment = Environment(
    profile="testing",
    env_file=tmp_path / ".env",
    environ={"APP_NAME": "test"},
)
```

The mapping is used as the process environment layer; no global process
environment is modified unless `apply_to_environ()` is called.

# __PROJECT_NAME__

A Klyro 0.3.0 application.

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/)

## Run

```bash
uv sync
uv run klyro serve
```

Open <http://127.0.0.1:8000>. The home route is a controller-rendered landing
page. JSON is available at `/api`, with a database-backed health check at
`/health`.

## Structure

```
app/
  controllers/    HTTP controllers
  exceptions/     Application exceptions
  middleware/     HTTP middleware
  models/         SQLAlchemy ORM models
  providers/      Service providers
  services/       Application services
bootstrap/        Application factory and ASGI entry point
config/           Namespaced configuration modules
database/         Migrations and seeders
resources/        Application resources
routes/           Route registration
storage/          Local application storage
tests/            Application tests
```

## Routes

- `GET /` — developer landing page
- `GET /api` — application information as JSON
- `GET /health` — database health check
- `POST /echo` — echo a JSON payload
- `GET /hello/{name}` — path parameter example

`routes/web.py` registers the example controller:

```python
app.controller("/", HomeController, only=("index",))
app.controller_action("GET", "/api", HomeController, "api")
app.controller_action("GET", "/health", HomeController, "health")
app.controller_action("POST", "/echo", HomeController, "echo")
app.controller_action("GET", "/hello/{name}", HomeController, "greet")
```

Conventional controller actions are `index`, `show`, `store`, `update`, and
`destroy`. Action methods receive `Request` and path parameters by name, and can
use `self.json(...)`, `self.text(...)`, `self.no_content()`, and
`self.redirect(...)`.

## Services and providers

`GreetingService` is registered by `AppServiceProvider`. Services use the
application's existing container and support constructor injection, singleton
lifetimes, and transient lifetimes:

```python
from klyro import Lifetime

application.register_service(MyService)
application.register_service(MyTransientService, lifetime=Lifetime.TRANSIENT)
```

Providers are discovered from `app/providers` at bootstrap. A provider's
`register()` method runs immediately; `boot()` runs once when the application
starts, after startup hooks.

## Configuration

Each `config/*.py` file defines a namespace:

```python
CONFIG = {"name": "example"}
ENVIRONMENTS = {"testing": {"debug": "true"}}
```

Read it with dotted access or a namespace:

```python
app.config.get_str("app.name")
app.config.namespace("server").get_int("port")
```

Values are immutable snapshots. Secret-named values are masked in repr output;
use `get_secret(...).reveal()` only where the raw value is required.

## Database

The generated configuration uses async SQLite by default. Models live in
`app/models`, seeders in `database/seeders`, and migrations in
`database/migrations` (created on demand).

```bash
uv run klyro make:model Note
uv run klyro make:migration create_notes_table
uv run klyro migrate
uv run klyro migrate:status
```

Destructive migration commands require confirmation; use `--force` for explicit
non-interactive approval. Production destructive migrations require `--force`.

PostgreSQL and MySQL URLs are implemented through `asyncpg` and `aiomysql`
extras. They are only certified when the corresponding integration tests are run
against live services. SQLite is the default tested target.

## Environment

Copy `.env.example` to `.env` and adjust locally. Precedence is:

1. Process environment
2. `.env.{profile}`
3. `.env`

`APP_ENV` selects `development`, `testing`, or `production`. In production,
debug output is forced off so internal error details never reach responses.
Never commit real credentials.

## Generators

Run from the project root or a subdirectory:

```bash
uv run klyro make:controller Billing
uv run klyro make:service Billing
uv run klyro make:middleware Audit
uv run klyro make:provider Billing
uv run klyro make:exception Payment
```

Use `--no-interaction` in CI and `--force` to overwrite an existing file.

`make:model` writes to `app/models`. `make:migration` autogenerates from the
models imported under `app.models`; pass `--no-autogenerate` for an empty
revision.

## Test and quality checks

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
```

## Local framework development

If `pyproject.toml` contains `[tool.uv.sources]` paths, they point at an editable
Klyro source checkout. Remove them when using published packages.

## License

MIT

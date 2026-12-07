# __PROJECT_NAME__

A Klyro 0.9.0 application.

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/)

## Run

```bash
uv sync
uv run klyro serve
```

Open <http://127.0.0.1:8000>. The home route is a single-page controller-rendered
landing screen. JSON is available at `/api`, with a database-backed health check at
`/health`.

## Structure

```
app/
  controllers/    HTTP controllers
  exceptions/     Application exceptions
  middleware/     HTTP middleware examples
  models/         SQLAlchemy ORM models
  providers/      Service providers
  services/       Application services
bootstrap/        Application factory and ASGI entry point
config/           Namespaced configuration modules
database/         Migrations and seeders
resources/
  views/          Layouts, pages, components, error templates
  assets/         CSS, JavaScript, images
public/           Public/static files
routes/           Route registration
storage/          Local application storage
tests/            Application tests
app/schedules.py  Recurring task registration
```

## Routes

- `GET /` — single-page landing screen
- `GET /api` — application information as JSON
- `GET /health` — database health check
- `POST /echo` — echo a JSON payload
- `GET /hello/{name}` — path parameter example

`routes/web.py` registers the example controller:

```python
app.controller_action("GET", "/", HomeController, "index", name="home")
app.controller_action("GET", "/api", HomeController, "api", name="api.info")
app.controller_action("GET", "/health", HomeController, "health", name="health")
app.controller_action("POST", "/echo", HomeController, "echo", name="echo")
app.controller_action("GET", "/hello/{name}", HomeController, "greet", name="greet")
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

## Infrastructure

The generated application registers `InfrastructureServiceProvider`:

- cache: memory by default; Redis via `CACHE_DRIVER=redis` and `REDIS_URL`
- queue: memory by default; Redis/arq via `QUEUE_DRIVER=redis`
- storage: local filesystem under `storage/app`; S3-compatible disks can be added
- scheduler: register tasks in `app/schedules.py`
- observability: request/correlation headers, metrics, health registry, optional tracing

```bash
uv run klyro cache:clear
uv run klyro queue:work --once
uv run klyro queue:failed
uv run klyro schedule:list
```

The in-memory queue is process-local. Use Redis for jobs shared between web and
worker processes. Redis, S3, and tracing are optional extras and are not claimed
as live-tested unless their services are configured.

## Views and assets

The home page is rendered with Jinja2 through `ViewEngine`:

```python
return self.views.render("pages/home.html", context, request=request)
```

Templates live under `resources/views` with `layouts/`, `pages/`, `components/`,
and `errors/`. HTML is escaped by default. `url()` generates named-route URLs and
`asset()` resolves static assets.

```bash
uv run klyro make:view users/index
uv run klyro assets:build
uv run klyro view:clear
```

`assets:build` fingerprints local assets into `public/static`. Vite is optional
and manifest-based. See the framework documentation for views, assets, and forms.

## API resources and OpenAPI

API resource, pagination, and OpenAPI tooling comes from `klyro-api`.

```bash
uv run klyro make:resource UserResource
uv run klyro make:api-controller UserController
uv run klyro api:docs --output openapi.json
```

Resources expose only declared fields and reject sensitive names. OpenAPI
documents are generated from `/api` routes and Pydantic request/response models.

## Vite and HTMX

Vite is optional (`klyro-vite`). Configure `config/vite.py`, run the Vite dev
server with `uv run klyro assets:dev`, and build prebuilt assets with
`uv run klyro assets:build --vite`. Node is not required at runtime for prebuilt
assets.

HTMX detection, partial rendering, and response headers are available from
`klyro_view.htmx`. Alpine.js helpers are available from `klyro_view.alpine`.

## Authentication and authorization

Run `uv run klyro make:auth` to create `config/security.py`, a minimal User
model, `AuthServiceProvider`, and `UserPolicy`. Then create a migration for the
User/security tables and let provider discovery register the auth provider.

```bash
uv run klyro make:policy UserPolicy
uv run klyro make:middleware AuthMiddleware
```

Argon2id hashing, session/API-token authentication, password reset, RBAC,
policies, CSRF, CORS, rate limiting, and audit events come from
`klyro-security`. Session and rate-limit stores are memory-backed by default;
use Redis for multiple processes. In-memory stores are not distributed.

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
uv run klyro test
uv run klyro test --coverage --cov-fail-under 80
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run klyro doctor
```

## Local framework development

If `pyproject.toml` contains `[tool.uv.sources]` paths, they point at an editable
Klyro source checkout. Remove them when using published packages.

## License

MIT

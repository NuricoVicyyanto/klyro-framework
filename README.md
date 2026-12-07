<p align="center">
  <img src="assets/klyro-logo.svg" alt="Klyro logo" width="144">
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-22D3EE.svg" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB.svg" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/ASGI-ready-6366F1.svg" alt="ASGI ready">
</p>

# Klyro

Klyro is an independent, modular, enterprise-oriented Python web framework with a
convention-driven developer experience. It is built directly on ASGI and mature
Python infrastructure, without coupling the kernel to a particular server or
deployment platform.

> **Status:** v1.0.0 — stable release. Build Beyond Boundaries. Public APIs are
> stable across the 1.x series, with documented compatibility and deprecation
> policies. The framework includes the kernel, async ORM/migrations, cache,
> queues, events, storage, scheduling, observability, authentication,
> authorization, views, API/OpenAPI, testing, CLI, and reference applications.

## Highlights

- ASGI-first kernel, controllers, middleware, routing, and dependency injection.
- Service providers with deterministic registration/boot ordering and discovery.
- Namespaced configuration, layered `.env` files, profiles, and secret masking.
- Production-safe exception handling with debug suppression.
- Async database manager with named connections, pooling, health checks, and
  graceful lifecycle integration.
- SQLAlchemy 2.x declarative ORM with base models, timestamps, serialization,
  relationship helpers, and explicit eager-loading defaults.
- Parameterized async query builder: filters, ordering, pagination, CRUD,
  aggregates, projections, and eager loading.
- Explicit session/transaction lifecycle with nested savepoints and per-request
  isolation.
- Alembic migration management with autogeneration, status, rollback, reset, and
  fresh workflows plus destructive-operation safeguards.
- Schema builder for tables, columns, indexes, foreign keys, and unique
  constraints.
- Seeder discovery/execution and deterministic factories.
- Cache, queue/worker, event, storage, and scheduler infrastructure with explicit
  service lifecycles and typed configuration.
- JSON logs, request/correlation IDs, metrics, health/readiness checks, error
  reporting, and optional OpenTelemetry tracing.
- Optional Redis cache/queue/locks, S3-compatible storage, and live-service test
  hooks that skip when not configured.
- Argon2id authentication with session and hashed API-token guards, password
  reset, security audit events, and brute-force protection.
- Deny-by-default RBAC, gates, policies, and authorization middleware.
- CSRF, explicit-origin CORS, security headers, trusted hosts/proxies, safe
  redirects, and memory/Redis rate limiting.
- Jinja2 view engine with layouts, components, filters, globals, extensions,
  autoescaping, development reload, and production caching.
- HTML, file, and streaming responses; Pydantic forms with old input/errors;
  flash messages; named route URL helpers; secure static assets; custom error
  pages; optional Vite manifest integration.
- Safe API resources with explicit fields, nested resources, collections, and
  sensitive-field rejection; offset and HMAC-signed cursor pagination.
- OpenAPI 3.1 generation from routes/Pydantic models, Swagger UI, ReDoc, bearer
  and session security schemes, and `api:docs`.
- HTMX detection/partials/headers and optional Alpine.js helpers.
- Optional Vite dev-server/HMR/production-manifest integration without a custom
  bundler.
- In-process ASGI test client, lifecycle fixtures, dependency overrides, database
  rollback/refresh harness, and Faker-backed factories.
- Redacted request/route/DI/config diagnostics, development debug middleware, SQL
  timing/N+1 profiling, job timing, and CLI `doctor`/`test` diagnostics.
- GitHub Actions quality, coverage, security, and package build workflows.
- CLI generators and database commands integrated with the existing command
  registry.
- Strict typing, Ruff, mypy, and deterministic SQLite-certified tests.

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/)

## Documentation

The complete documentation map is in **[docs/index.md](docs/index.md)**. It
guides for getting started, fundamentals, routing, controllers, middleware,
dependency injection, configuration, database, migrations, authentication,
authorization, cache, queues, events, storage, scheduling, views, frontend, API,
testing, performance, deployment, security, observability, plugins, upgrade, and
troubleshooting.

## Installation

Klyro v1.0.0 is developed and consumed from this monorepo:

```bash
git clone https://github.com/NuricoVicyyanto/klyro-framework.git
cd klyro-framework
uv sync
uv run klyro --version
```

Installable distributions:

- `klyro-core` — framework kernel (import: `klyro`)
- `klyro-cli` — command line and generators (import: `klyro_cli`)
- `klyro-database` — database engine, ORM, migrations, seeders (import: `klyro_database`)
- `klyro-infrastructure` — cache, queue, events, storage, scheduler, observability (import: `klyro_infrastructure`)
- `klyro-security` — authentication, sessions, tokens, RBAC, web security (import: `klyro_security`)
- `klyro-view` — Jinja2 views, HTML/streaming responses, assets, forms, errors (import: `klyro_view`)
- `klyro-api` — API resources, pagination, OpenAPI 3.1 (import: `klyro_api`)
- `klyro-vite` — optional Vite manifest, HMR, and asset helpers (import: `klyro_vite`)
- `klyro-testing` — test client, database harness, factories, diagnostics, profiling (import: `klyro_testing`)

Optional infrastructure extras:

```bash
pip install "klyro-infrastructure[redis]"   # cache, distributed locks
pip install "klyro-infrastructure[queue]"   # arq Redis queue worker
pip install "klyro-infrastructure[s3]"      # S3-compatible storage
pip install "klyro-infrastructure[otel]"    # OpenTelemetry tracing
pip install "klyro-security[redis]"         # shared sessions, rate limits, reset tokens
```

Optional database drivers:

```bash
pip install "klyro-database[postgres]"   # asyncpg
pip install "klyro-database[mysql]"      # aiomysql
```

## Quick start

```bash
klyro new hello-world
cd hello-world
klyro install
klyro serve
```

Open <http://127.0.0.1:8000>. The default page is a single full-screen,
controller-rendered landing page with request middleware, a service provider,
and an async SQLite database manager. JSON is available at `/api`, with database
health at `/health`.

When Klyro is installed from this source checkout, `klyro new` adds local
`[tool.uv.sources]` paths so generated projects use the local framework packages.
Remove those paths when using published releases. From the repository root, the
same workflow is available with `uv run klyro ...`.

## Database quick start

```bash
uv run klyro make:model Note
uv run klyro make:migration create_notes_table
uv run klyro migrate
uv run klyro migrate:status
```

A model:

```python
from klyro_database import Model
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column


class Note(Model):
    __tablename__ = "notes"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
```

Queries and transactions:

```python
from klyro_database import DatabaseManager

manager = app.container.resolve(DatabaseManager)

async with manager.transaction() as session:
    note = await session.query(Note).create(name="First")
    notes = await session.query(Note).where(Note.name == "First").get()
    found = await session.query(Note).find(note.id)
    count = await session.query(Note).count()
```

Sessions are created per context and are never global. See
[docs/database/queries.md](docs/database/queries.md) and [docs/database/transactions.md](docs/database/transactions.md).

## Infrastructure quick start

```python
from dataclasses import dataclass

from klyro_infrastructure import CacheManager, Job, JobContext, QueueManager


@dataclass(slots=True)
class SendWelcomeEmail(Job):
    user_id: int

    async def handle(self, context: JobContext) -> None: ...
```

```python
cache = app.container.resolve(CacheManager)
await cache.store().set("user:1", {"name": "Ada"}, ttl=60)

queue = app.container.resolve(QueueManager)
await queue.dispatch(SendWelcomeEmail(user_id=1))
```

```bash
uv run klyro cache:clear
uv run klyro queue:work
uv run klyro queue:failed
uv run klyro schedule:list
uv run klyro schedule:run
```

The generated application registers `InfrastructureServiceProvider` and provides
memory/local defaults. Redis, S3-compatible storage, and OpenTelemetry are
optional extras; the repository does not claim them as live-certified unless the
corresponding services are configured. See [docs/infrastructure/index.md](docs/infrastructure/index.md).

## Security quick start

```bash
uv run klyro make:auth
uv run klyro make:policy UserPolicy
```

`make:auth` creates `config/security.py`, a minimal User model, a security
provider, and a policy without overwriting existing files. Register the generated
`AuthServiceProvider` through provider discovery, create a migration for the
User/security tables, and configure `security.user_model`.

```python
from klyro_security import Auth

auth = app.container.resolve(Auth)
principal = await auth.login(request, "ada@example.com", "secret")
if await auth.can(request, "users.update"):
    ...
```

Argon2id hashing runs off the event loop. API and reset tokens are stored only as
hashes. Session cookies are HttpOnly, SameSite=Lax, and Secure on HTTPS/production.
Authorization is deny-by-default. See [docs/security/authentication.md](docs/security/authentication.md),
[docs/security/authorization.md](docs/security/authorization.md), and [docs/security/web-security.md](docs/security/web-security.md).

## Views and assets quick start

```python
from klyro_view import View

return View.render("pages/home.html", {"title": "Welcome"}, request=request)
```

```bash
uv run klyro make:view users/index
uv run klyro assets:build
uv run klyro view:clear
```

The generated skeleton includes `layouts/app.html`, `pages/home.html`,
`components/`, `errors/`, `resources/assets`, and `public/`. Jinja2 autoescapes
HTML by default. `assets:build` fingerprints local assets; Vite integration is
optional and manifest-based. See [docs/frontend/views.md](docs/frontend/views.md),
[docs/frontend/assets.md](docs/frontend/assets.md), and [docs/frontend/forms.md](docs/frontend/forms.md).

## API and frontend quick start

```python
from klyro_api import Resource, ResourceCollection


class UserResource(Resource[User]):
    type = "users"
    fields = ("id", "email", "name")
```

```bash
uv run klyro make:resource UserResource
uv run klyro make:api-controller UserController
uv run klyro api:docs --output openapi.json
uv run klyro assets:dev
uv run klyro assets:build --vite
```

Resources expose only declared fields and reject sensitive names. Cursor
pagination uses HMAC-signed deterministic keyset tokens. OpenAPI documents reuse
Pydantic schemas and can mount Swagger UI/ReDoc. HTMX and Alpine helpers live in
`klyro-view`; Vite is optional and does not make Node a runtime dependency.
See [docs/api/index.md](docs/api/index.md), [docs/frontend/vite.md](docs/frontend/vite.md), and
[docs/frontend/htmx-alpine.md](docs/frontend/htmx-alpine.md).

## Testing quick start

```python
from klyro_testing import TestClient

async with TestClient(app) as client:
    response = await client.get("/")
    response.assert_ok()
```

```bash
uv run klyro test
uv run klyro test --coverage --cov-fail-under 80
uv run klyro doctor
uv run klyro config:check --strict
uv run klyro doctor --production
uv run klyro debug:routes
uv run klyro debug:config
uv run klyro benchmark --iterations 2000
```

Database harnesses reject production URLs, and factories work with the existing
Klyro ORM. Debug output is redacted; profiling is opt-in and disabled in
production by default. Benchmark results include environment metadata and
mean/p50/p95/p99 latency; compare against a stored baseline on the same hardware.
See [docs/testing/index.md](docs/testing/index.md),
[docs/testing/debugging.md](docs/testing/debugging.md), [docs/testing/profiling.md](docs/testing/profiling.md),
[docs/testing/quality.md](docs/testing/quality.md), and
[docs/performance/index.md](docs/performance/index.md).

## Reference applications

Runnable examples live in [`examples/`](examples/README.md):

- [`hello_world`](examples/hello_world/README.md) — routing and responses.
- [`rest_api`](examples/rest_api/README.md) — resources, collections, OpenAPI.
- [`full_stack`](examples/full_stack/README.md) — Jinja2 views and JSON.
- [`background_jobs`](examples/background_jobs/README.md) — queue dispatch/worker.

```bash
uv run uvicorn examples.hello_world.app:app --reload
uv run pytest tests/integration/test_examples.py -q
```

## Repository layout

```
packages/klyro-core/      Framework kernel (import: klyro)
packages/klyro-cli/       CLI, generators, project template (import: klyro_cli)
packages/klyro-database/  Async database engine and ORM (import: klyro_database)
packages/klyro-infrastructure/  Cache, queues, events, storage, scheduler, observability
packages/klyro-security/  Authentication, authorization, sessions, tokens, web security
packages/klyro-view/      Jinja2 views, assets, forms, HTML/streaming responses
packages/klyro-api/       API resources, pagination, OpenAPI 3.1
packages/klyro-vite/      Optional Vite manifest/dev-server/HMR helpers
packages/klyro-testing/   Test client, database harness, factories, diagnostics
packages/klyro-*/tests/   Package unit/integration tests
tests/integration/        Cross-package and acceptance tests
docs/                     Documentation by category; start at docs/index.md
```

## Application structure

```
app/
  controllers/
  exceptions/
  middleware/
  models/
  providers/
  services/
bootstrap/       application factory and ASGI entry point (bootstrap.app:app)
config/          app, server, database, infrastructure, security, views, assets
database/        migrations and seeders
resources/
  views/         layouts, pages, components, error templates
  assets/        CSS, JavaScript, images
public/           public static files
routes/
storage/
tests/
app/schedules.py recurring task registration
.env.example
pyproject.toml
README.md
```

## Database compatibility

| Driver | URL family | Status |
| --- | --- | --- |
| SQLite | `sqlite+aiosqlite:///...` | Certified by the default integration suite |
| PostgreSQL | `postgresql+asyncpg://...` | Implemented; optional live-service test; not certified in this environment |
| MySQL | `mysql+aiomysql://...` | Implemented; optional live-service test; not certified in this environment |

PostgreSQL/MySQL integration tests run only when `KLYRO_TEST_POSTGRES_URL` or
`KLYRO_TEST_MYSQL_URL` points to a real service. The framework never requires
Docker. See [docs/database/compatibility.md](docs/database/compatibility.md).

## Controllers, services, and providers

```python
from klyro import Application, Controller, JSONResponse, ServiceProvider


class HomeController(Controller):
    async def index(self) -> JSONResponse:
        return self.json({"status": "ok"})


class AppServiceProvider(ServiceProvider):
    def register(self) -> None:
        self.app.register_service(MyService)


app = Application()
app.register_provider(AppServiceProvider)
app.controller("/", HomeController, only=("index",))
```

Conventional actions are `index`, `show`, `store`, `update`, and `destroy`.
Controllers use the existing container and request/path/service injection. See
[docs/framework/controllers.md](docs/framework/controllers.md) and [docs/framework/providers.md](docs/framework/providers.md).

## Configuration and environment

`config/app.py` defines the `app` namespace; `config/database.py` defines named
database connections. Configuration is immutable, validated, and profile-aware.
Environment precedence is process environment > `.env.{profile}` > `.env`.
Profiles are `development`, `testing`, and `production`. Production forces debug
off, and secret-named values are masked in config/environment repr output.

See [docs/framework/configuration.md](docs/framework/configuration.md) and
[docs/framework/environment.md](docs/framework/environment.md).

## Generators and CLI

```bash
klyro make:controller Billing
klyro make:service Billing
klyro make:middleware Audit
klyro make:provider Billing
klyro make:exception Payment
klyro make:model Note
klyro make:policy UserPolicy
klyro make:auth
klyro make:migration create_notes_table
klyro migrate
klyro migrate:status
klyro migrate:rollback --steps 1 --force
klyro migrate:reset --force
klyro migrate:fresh --force
klyro db:seed [--seeder ClassName]
klyro cache:clear [--store NAME] [--namespace NAME]
klyro queue:work [--once]
klyro queue:failed [--json]
klyro queue:retry JOB_ID [--all]
klyro queue:flush [--force]
klyro schedule:list
klyro schedule:run
klyro make:view users/index
klyro view:clear
klyro assets:build
klyro assets:build --vite
klyro assets:dev
klyro assets:manifest
klyro make:resource UserResource
klyro make:api-controller UserController
klyro api:docs --output openapi.json
klyro install
klyro test [--coverage]
klyro doctor
klyro config:check
klyro db:check
klyro debug:routes
klyro debug:config
```

Destructive migration commands require confirmation. `--force` is the explicit
non-interactive approval flag; production destructive migrations always require
it. The CLI keeps the existing command registry, isolated CLI builder, test
utility, and exit-code conventions. See [docs/framework/cli.md](docs/framework/cli.md).

## Development

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
```

The suite covers core/CLI/database/infrastructure/security/view unit tests, SQLite
integration tests, migrations, transactions, relationships, schema operations,
seeders, factories, cache TTL/namespaces, queue retries/timeouts/failures, events
and queued listeners, local storage and path security, scheduler triggers/locks,
observability, Argon2id hashing, authentication, session fixation/expiry, hashed
API tokens, password reset, RBAC/policies, CSRF/CORS/rate limits, Jinja2
inheritance/components/escaping, URL helpers, static asset security, forms/flash,
custom error pages, API resources/pagination/OpenAPI, Vite manifests/HMR, HTMX and
Alpine helpers, in-process ASGI testing, database isolation, factories, redacted
diagnostics, profiling, CLI doctor/test/benchmark commands, bounded request
concurrency/timeouts/body limits, queue worker concurrency and idempotency, cache
failover, strict production configuration checks, health/readiness/liveness,
generated-project acceptance, and a live Uvicorn server.
PostgreSQL/MySQL/Redis/S3 tests skip unless explicit service URLs are configured.

## Architecture

See [docs/framework/architecture.md](docs/framework/architecture.md) for package
boundaries, database and infrastructure lifecycles, public contracts, security
boundaries, and acceptance verification. Release notes are in
[RELEASE_NOTES.md](RELEASE_NOTES.md), upgrade steps in [UPGRADE.md](UPGRADE.md),
and history in [CHANGELOG.md](CHANGELOG.md). The full documentation map is in
[docs/index.md](docs/index.md). PyPI build and publishing instructions are in
[docs/release/publishing.md](docs/release/publishing.md).

## Community

- [Contributing](CONTRIBUTING.md)
- [Code of Conduct](CODE_OF_CONDUCT.md)
- [Security policy](SECURITY.md)

## License

Klyro is released under the [MIT License](LICENSE).

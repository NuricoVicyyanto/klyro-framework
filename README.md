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

> **Status:** v0.5.1 — enterprise infrastructure plus the v0.4 security scope.
> Async cache, queues/workers, events, storage, scheduling, observability,
> Argon2id authentication, sessions, hashed API tokens, password reset, RBAC,
> policies, CSRF, CORS, rate limiting, and security audit events. The v0.1–v0.3
> kernel, ORM, migrations, and generated application contracts remain compatible.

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
- CLI generators and database commands integrated with the existing command
  registry.
- Strict typing, Ruff, mypy, and deterministic SQLite-certified tests.

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/)

## Installation

Klyro v0.5.1 is developed and consumed from this monorepo:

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
uv run klyro new hello-world
cd hello-world
uv sync
uv run klyro serve
```

Open <http://127.0.0.1:8000>. The default page is a controller-rendered
developer dashboard with request middleware, a service provider, and an async
SQLite database manager. JSON is available at `/api`, with database health at
`/health`.

<p align="center">
  <img src="assets/klyro-dashboard-preview.png" alt="Klyro generated application dashboard" width="100%">
</p>

When Klyro is installed from this source checkout, `klyro new` adds local
`[tool.uv.sources]` paths so generated projects use the local framework packages.
Remove those paths when using published releases.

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
[docs/queries.md](docs/queries.md) and [docs/transactions.md](docs/transactions.md).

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
corresponding services are configured. See [docs/infrastructure.md](docs/infrastructure.md).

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
Authorization is deny-by-default. See [docs/authentication.md](docs/authentication.md),
[docs/authorization.md](docs/authorization.md), and [docs/web-security.md](docs/web-security.md).

## Repository layout

```
packages/klyro-core/      Framework kernel (import: klyro)
packages/klyro-cli/       CLI, generators, project template (import: klyro_cli)
packages/klyro-database/  Async database engine and ORM (import: klyro_database)
packages/klyro-infrastructure/  Cache, queues, events, storage, scheduler, observability
packages/klyro-security/  Authentication, authorization, sessions, tokens, web security
packages/klyro-*/tests/   Package unit/integration tests
tests/integration/        Cross-package and acceptance tests
docs/architecture.md      v0.5.1 architecture and contracts
docs/infrastructure.md    Cache, queue, storage, scheduler, observability guide
docs/authentication.md    Authentication, sessions, tokens, password reset
docs/authorization.md     Roles, permissions, gates, policies, middleware
docs/web-security.md      CSRF, CORS, rate limits, headers, proxies, redirects
docs/database.md          Database configuration and connection manager
docs/models.md            ORM model guide
docs/queries.md           Query builder guide
docs/relationships.md     Relationship and eager-loading guide
docs/migrations.md        Alembic migration guide
docs/schema.md            Schema builder guide
docs/transactions.md      Session and transaction guide
docs/seeders.md           Seeder and factory guide
docs/database-compatibility.md  Driver compatibility matrix
docs/controllers.md       Controller guide
docs/providers.md         Service provider guide
docs/configuration.md     Configuration guide
docs/environment.md       Environment guide
docs/cli.md               CLI reference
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
config/          app, server, database, cache, queue, storage, scheduler, logging
database/        migrations and seeders
app/schedules.py recurring task registration
resources/
routes/
storage/
tests/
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
Docker. See [docs/database-compatibility.md](docs/database-compatibility.md).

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
[docs/controllers.md](docs/controllers.md) and [docs/providers.md](docs/providers.md).

## Configuration and environment

`config/app.py` defines the `app` namespace; `config/database.py` defines named
database connections. Configuration is immutable, validated, and profile-aware.
Environment precedence is process environment > `.env.{profile}` > `.env`.
Profiles are `development`, `testing`, and `production`. Production forces debug
off, and secret-named values are masked in config/environment repr output.

See [docs/configuration.md](docs/configuration.md) and
[docs/environment.md](docs/environment.md).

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
```

Destructive migration commands require confirmation. `--force` is the explicit
non-interactive approval flag; production destructive migrations always require
it. The CLI keeps the existing command registry, isolated CLI builder, test
utility, and exit-code conventions. See [docs/cli.md](docs/cli.md).

## Development

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
```

The suite covers core/CLI/database/infrastructure/security unit tests, SQLite
integration tests, migrations, transactions, relationships, schema operations,
seeders, factories, cache TTL/namespaces, queue retries/timeouts/failures, events
and queued listeners, local storage and path security, scheduler triggers/locks,
observability, Argon2id hashing, authentication, session fixation/expiry, hashed
API tokens, password reset, RBAC/policies, CSRF/CORS/rate limits, generated-project
acceptance, and a live Uvicorn server. PostgreSQL/MySQL/Redis/S3 tests skip unless
explicit service URLs are configured.

## Architecture

See [docs/architecture.md](docs/architecture.md) for package boundaries, database
and infrastructure lifecycles, public contracts, security boundaries, and
acceptance verification. The implementation plan is in
[docs/v0.5.0-plan.md](docs/v0.5.0-plan.md). The requested v0.4 security scope is
documented in [docs/v0.4.0-security-plan.md](docs/v0.4.0-security-plan.md).
Release history is in [CHANGELOG.md](CHANGELOG.md).

## Community

- [Contributing](CONTRIBUTING.md)
- [Code of Conduct](CODE_OF_CONDUCT.md)
- [Security policy](SECURITY.md)

## License

Klyro is released under the [MIT License](LICENSE).

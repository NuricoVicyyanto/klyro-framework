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

> **Status:** v0.3.0 — database engine and ORM. Async SQLAlchemy 2.x connections,
> ORM models, query builder, relationships, transactions, schema builder, Alembic
> migrations, seeders, factories, and database CLI commands. Authentication,
> queues, caching, and schedulers remain out of scope.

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
- CLI generators and database commands integrated with the existing command
  registry.
- Strict typing, Ruff, mypy, and deterministic SQLite-certified tests.

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/)

## Installation

Klyro v0.3.0 is developed and consumed from this monorepo:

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

## Repository layout

```
packages/klyro-core/      Framework kernel (import: klyro)
packages/klyro-cli/       CLI, generators, project template (import: klyro_cli)
packages/klyro-database/  Async database engine and ORM (import: klyro_database)
packages/klyro-*/tests/   Package unit/integration tests
tests/integration/        Cross-package and acceptance tests
docs/architecture.md      v0.3.0 architecture and contracts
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
config/          app, server, database, cache, logging
database/        migrations and seeders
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
klyro make:migration create_notes_table
klyro migrate
klyro migrate:status
klyro migrate:rollback --steps 1 --force
klyro migrate:reset --force
klyro migrate:fresh --force
klyro db:seed [--seeder ClassName]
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

The suite covers core/CLI/database unit tests, SQLite integration tests,
migrations, transactions, relationships, schema operations, seeders, factories,
generated-project acceptance, and a live Uvicorn server. PostgreSQL/MySQL tests
skip unless explicit service URLs are configured.

## Architecture

See [docs/architecture.md](docs/architecture.md) for package boundaries, database
lifecycle, public contracts, security boundaries, and acceptance verification.
The implementation plan is in [docs/v0.3.0-plan.md](docs/v0.3.0-plan.md).

## Community

- [Contributing](CONTRIBUTING.md)
- [Code of Conduct](CODE_OF_CONDUCT.md)
- [Security policy](SECURITY.md)

## License

Klyro is released under the [MIT License](LICENSE).

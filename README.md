<p align="center">
  <img src="assets/klyro-logo.svg" alt="Klyro logo" width="144">
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-22D3EE.svg" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB.svg" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/ASGI-ready-6366F1.svg" alt="ASGI ready">
  <img src="https://img.shields.io/badge/Stable-1.0.0-16A34A.svg" alt="Stable 1.0.0">
</p>

# Klyro

**Build Beyond Boundaries.**

Klyro is an independent, modular, async-native Python web framework built for professional applications, APIs, and enterprise systems. It combines a convention-driven developer experience with ASGI, SQLAlchemy 2.x, Jinja2, Click, and other established libraries from the Python ecosystem.

Designed to be installed, understood, extended, tested, deployed, and maintained, Klyro prioritizes engineering transparency. The framework never hides incomplete features behind documentation claims, clearly labels optional external services, and limits all performance and security claims strictly to measured evidence.

## Project status

- **Current release:** 1.1.0
- **Release class:** stable
- **Compatibility:** documented public APIs are preserved across the 1.x series
- **Python:** CPython 3.11 and 3.12 are certified
- **License:** MIT
- **Security:** see [SECURITY.md](SECURITY.md)
- **Documentation:** see [docs/index.md](docs/index.md)

Klyro 1.0.0 was the first stable release. Klyro 1.1.0 is the current minor release. No documented v0.1 through v0.9 public
API was removed or renamed. New deprecations are announced before removal under
the [deprecation policy](docs/compatibility/deprecation-policy.md).

## Preview

![Klyro generated application landing page](assets/klyro-dashboard-preview.png)

## Design principles

- **Async-native:** request handling, database access, cache, queues, and
  infrastructure adapters use `asyncio` without a separate runtime.
- **Modular:** the kernel stays independent of SQLAlchemy, Alembic, Redis,
  APScheduler, aioboto3, and database drivers.
- **Convention-driven:** controllers, providers, configuration namespaces, and
  generators follow consistent patterns.
- **Explicit over implicit:** dependencies, transactions, authorization, and
  service lifecycles are visible in code.
- **Production-oriented:** request limits, graceful shutdown, health checks,
  redaction, and strict diagnostics are built in.
- **Compatibility-aware:** public contracts are tested and versioned together.

## Capabilities

### Application kernel

- ASGI application, controllers, routing, middleware, and dependency injection.
- Service providers with deterministic registration and boot ordering.
- Namespaced configuration, layered `.env` loading, profiles, and secret masking.
- Production-safe exception handling with debug suppression.
- Request body limits, request timeouts, bounded concurrency, and cancellation
  safety.

### Data and persistence

- Async database manager with named connections, pooling, and health checks.
- SQLAlchemy 2.x declarative models with timestamps and serialization.
- Parameterized query builder with filters, ordering, pagination, CRUD,
  aggregates, projections, and eager loading.
- Explicit sessions and transactions with nested savepoints.
- Alembic migrations with autogeneration, status, rollback, reset, and fresh
  workflows.
- Seeder discovery and deterministic factories.

### Infrastructure

- Memory and Redis cache stores with TTL, namespaces, and failover.
- In-memory and Redis queue adapters with retries, delays, timeouts, failed-job
  inspection, worker concurrency, backpressure, idempotency, and graceful stop.
- Async events, subscribers, queued listeners, and package discovery.
- Local and S3-compatible storage with upload limits and path traversal checks.
- Interval, daily, weekly, and monthly schedules with overlap prevention.
- JSON logs, request and correlation IDs, metrics, health checks, error
  reporting, and optional OpenTelemetry request tracing.

### Security

- Argon2id password hashing performed off the event loop.
- Server-side sessions with fixation protection, idle expiry, and absolute
  expiry.
- Hashed API tokens with expiry, revocation, and last-use tracking.
- Single-use, expiring password reset tokens.
- Deny-by-default RBAC, gates, policies, and authorization middleware.
- CSRF, explicit-origin CORS, security headers, trusted hosts and proxies,
  safe redirects, and memory or Redis rate limiting.
- Security audit events that exclude passwords, raw tokens, and session IDs.

### Presentation and API

- Jinja2 view engine with layouts, components, filters, globals, autoescaping,
  development reload, and production caching.
- HTML, file, and streaming responses.
- Pydantic forms, old input, validation errors, and flash messages.
- Named route URL helpers and secure static asset handling.
- Optional Vite manifest, development server, HMR, and React refresh helpers.
- HTMX partial rendering and optional Alpine.js helpers.
- Explicit API resources that reject sensitive field names.
- Offset and HMAC-signed cursor pagination.
- OpenAPI 3.1 generation, Swagger UI, ReDoc, and `api:docs`.

### Testing and operations

- In-process ASGI test client with lifecycle, cookie, upload, and concurrency
  support.
- Database isolation, rollback scopes, factories, and deterministic test data.
- Redacted request, route, container, and configuration diagnostics.
- Opt-in request, SQL, N+1, memory, and job profiling.
- `klyro doctor`, `klyro config:check`, `klyro debug:routes`, and
  `klyro benchmark`.
- GitHub Actions quality, coverage, security, and package build workflows.

## Requirements

- Python 3.11 or newer. Python 3.11 and 3.12 are certified.
- [uv](https://docs.astral.sh/uv/) for the recommended workflow.
- SQLite through `aiosqlite` for the default database.

## Installation

After the release is available on the package index:

```bash
pip install "klyro-cli==1.1.0"
klyro --version
```

From this source checkout:

```bash
git clone https://github.com/klyro-labs/klyro-framework.git
cd klyro-framework
uv sync
uv run klyro --version
```

### Distributions

| Distribution | Import | Responsibility |
| --- | --- | --- |
| `klyro-core` | `klyro` | Kernel, HTTP, routing, middleware, DI, providers, configuration |
| `klyro-cli` | `klyro_cli` | CLI, generators, project skeleton |
| `klyro-database` | `klyro_database` | Async SQLAlchemy ORM, queries, migrations, seeders |
| `klyro-infrastructure` | `klyro_infrastructure` | Cache, queues, events, storage, scheduler, observability |
| `klyro-security` | `klyro_security` | Authentication, sessions, tokens, RBAC, web security |
| `klyro-view` | `klyro_view` | Jinja2 views, assets, forms, HTML responses |
| `klyro-api` | `klyro_api` | Resources, pagination, OpenAPI 3.1 |
| `klyro-vite` | `klyro_vite` | Optional Vite manifest and development helpers |
| `klyro-testing` | `klyro_testing` | Test client, database harness, factories, diagnostics |

### Optional extras

```bash
pip install "klyro-database[postgres]"      # asyncpg
pip install "klyro-database[mysql]"         # aiomysql
pip install "klyro-infrastructure[redis]"   # Redis cache and locks
pip install "klyro-infrastructure[queue]"   # arq Redis queue
pip install "klyro-infrastructure[s3]"      # S3-compatible storage
pip install "klyro-infrastructure[otel]"    # OpenTelemetry tracing
pip install "klyro-security[redis]"         # shared sessions, rate limits, reset
```

Optional adapters are implemented and contract-tested. They are not claimed as
live-certified unless their integration tests run against real services. See the
[compatibility matrix](docs/compatibility/index.md).

## Quick start

```bash
klyro new hello-world
cd hello-world
klyro install
klyro serve
```

Open <http://127.0.0.1:8000>. The generated application provides a
controller-rendered landing page, JSON at `/api`, database health at `/health`,
readiness at `/health/ready`, and liveness at `/health/live`.

From the repository root, the same workflow is available with `uv run`:

```bash
uv run klyro new hello-world
cd hello-world
uv run klyro install
uv run klyro serve
```

Generated projects from a source checkout include local `[tool.uv.sources]`
entries. Remove those entries when using published packages.

## Documentation

The complete documentation map is in [docs/index.md](docs/index.md). Primary
entry points:

| Guide | Purpose |
| --- | --- |
| [Getting started](docs/getting-started/index.md) | Installation and first application |
| [Tutorial](docs/getting-started/tutorial.md) | Controller, model, migration, and tests |
| [Architecture](docs/architecture/index.md) | Package boundaries and lifecycle |
| [Architecture handbook (Word)](docs/Klyro_Technical_Architecture_and_Forward_Roadmap_v1.0.docx) | 117-page technical, product, security, operations, and roadmap handbook |
| [Fundamentals](docs/fundamentals/index.md) | Request lifecycle and core concepts |
| [CLI reference](docs/framework/cli.md) | Commands, generators, and exit behavior |
| [API reference](docs/api-reference/index.md) | Public exports by package |
| [Security model](docs/security/security-model.md) | Trust boundaries and controls |
| [Production checklist](docs/security/production-checklist.md) | Deployment security gate |
| [Deployment](docs/deployment/index.md) | Systemd, Nginx, workers, and scheduler |
| [Release notes](RELEASE_NOTES.md) | 1.0.0 release summary |
| [Upgrade guide](UPGRADE.md) | Upgrade instructions and compatibility notes |

## Repository layout

```text
packages/
  klyro-core/              Framework kernel (import: klyro)
  klyro-cli/               CLI, generators, project template (import: klyro_cli)
  klyro-database/          Async database engine and ORM (import: klyro_database)
  klyro-infrastructure/    Cache, queues, events, storage, scheduler, observability
  klyro-security/          Authentication, authorization, sessions, tokens
  klyro-view/              Jinja2 views, assets, forms, HTML responses
  klyro-api/               API resources, pagination, OpenAPI 3.1
  klyro-vite/              Optional Vite manifest and development helpers
  klyro-testing/           Test client, database harness, factories, diagnostics
examples/                  Reference applications
tests/integration/         Cross-package and release acceptance tests
benchmarks/                Reproducible performance benchmarks
docs/                      Documentation by category
.github/workflows/         CI quality, test, and package build workflows
```

## Development

```bash
git clone https://github.com/klyro-labs/klyro-framework.git
cd klyro-framework
uv sync
```

Run the quality gates before opening a pull request:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run bandit -r packages -x "*/templates/*,*/tests/*"
uv run pip-audit
```

The v1.0.0 verification baseline is 448 passing tests, 9 skipped external-service
tests, and 84.38 percent source coverage. CI enforces an 80 percent coverage
floor. Optional PostgreSQL, MySQL, Redis, and S3 tests require explicit service
configuration and are not reported as certified when skipped.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the full contributor workflow and
[docs/testing/quality.md](docs/testing/quality.md) for quality policy.

## Compatibility

| Driver | Status | Evidence |
| --- | --- | --- |
| SQLite | Certified | Default integration suite |
| PostgreSQL | Implemented, not live-certified | Optional test with `KLYRO_TEST_POSTGRES_URL` |
| MySQL | Implemented, not live-certified | Optional test with `KLYRO_TEST_MYSQL_URL` |
| Redis cache, queue, sessions, rate limits | Contract-tested, not live-certified | fakeredis and optional live tests |
| S3-compatible storage | Contract-tested, not live-certified | Optional test with `KLYRO_TEST_S3_BUCKET` |
| Python 3.11 and 3.12 | Certified | CI matrix and local verification |
| macOS, Python 3.13+, PyPy | Not certified | No test evidence |

Compatibility guarantees and exceptions are documented in
[docs/compatibility/backward-compatibility.md](docs/compatibility/backward-compatibility.md).

## Security

Report vulnerabilities privately through the process in [SECURITY.md](SECURITY.md).
Do not open public issues for security reports.

Klyro provides tested controls for authentication, authorization, sessions,
tokens, CSRF, CORS, rate limiting, security headers, trusted hosts and proxies,
safe redirects, upload paths, secret redaction, and production error handling.
These controls reduce common risks. They are not a substitute for a deployment
security review, and Klyro does not claim zero vulnerabilities or a formal
penetration test.

## Community

Klyro is a project for people with different backgrounds, experience levels, and
perspectives. Participation is governed by the
[Code of Conduct](CODE_OF_CONDUCT.md).

- [Contributing](CONTRIBUTING.md): development setup, coding standards, and pull
  request process.
- [Security policy](SECURITY.md): supported versions, reporting, scope, and
  disclosure.
- [Code of Conduct](CODE_OF_CONDUCT.md): expected behavior, enforcement, and
  reporting.
- [Documentation](docs/index.md): guides, reference material, and operations.

Use GitHub issues for reproducible bugs and feature proposals. Use private
security advisories for vulnerabilities. Use conduct reporting channels for
behavior concerns. Do not disclose personal or sensitive information in public
threads.

## License

Klyro is released under the [MIT License](LICENSE).

Copyright (c) 2026 Klyro contributors.

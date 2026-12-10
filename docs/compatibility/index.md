# Compatibility Matrix

Compatibility claims below are limited to what the repository's default and
optional tests actually exercise. "Implemented" means the code path exists and is
covered by unit or contract tests. It does not mean a live external service has
been certified.

## Runtime and platform

| Target | Status | Evidence |
| --- | --- | --- |
| CPython 3.11 | Certified in CI | GitHub Actions test matrix |
| CPython 3.12 | Certified in CI and locally | CI matrix; local full suite on 3.12.10 |
| CPython 3.13+ | Not certified | No CI job or full-suite run |
| PyPy | Not certified | No CI job or full-suite run |
| Linux (Ubuntu) | Certified in CI | Quality, test, and package jobs on `ubuntu-latest` |
| Windows 11 | Locally verified | Full suite and benchmark run on Windows 11 / AMD64 |
| macOS | Not certified | No CI job in this repository |
| Free-threaded CPython | Not certified | No build or test evidence |

`requires-python` is `>=3.11`. Do not treat that metadata as certification for
versions outside the matrix above.

## Databases

| Driver | Status | Evidence |
| --- | --- | --- |
| SQLite (`aiosqlite`) | Certified | Default suite: CRUD, relationships, transactions, schema, migrations, seeders, concurrency |
| PostgreSQL (`asyncpg`) | Implemented, not live-certified | Code path and optional test gated by `KLYRO_TEST_POSTGRES_URL` |
| MySQL (`aiomysql`) | Implemented, not live-certified | Code path and optional test gated by `KLYRO_TEST_MYSQL_URL` |

No PostgreSQL or MySQL service was available during v1.0.0 verification. The
optional tests skip when their environment variables are absent; they are not
reported as passing.

## Cache, queue, and storage

| Capability | Status | Evidence |
| --- | --- | --- |
| In-memory cache | Certified | Default cache tests |
| Redis cache | Contract-tested, not live-certified | `fakeredis` tests; live test gated by `KLYRO_TEST_REDIS_URL` |
| Cache failover to fallback store | Certified | Deterministic primary-failure test |
| In-memory queue | Certified | Dispatch, retry, delay, timeout, failed-job, concurrency, idempotency tests |
| Redis/arq queue | Implemented, not live-certified | Adapter tests without a live broker; no default live certification |
| Local storage | Certified | Default storage tests |
| S3-compatible storage | Contract-tested, not live-certified | Optional test gated by `KLYRO_TEST_S3_BUCKET` |
| Scheduler | Certified in-process | Default scheduler tests; shared Redis lock not live-certified |

## Security state backends

| Capability | Status | Evidence |
| --- | --- | --- |
| In-memory sessions | Certified | Default security tests |
| Redis sessions | Contract-tested, not live-certified | Optional test gated by `KLYRO_TEST_REDIS_URL` |
| In-memory rate limiting | Certified | Default security tests |
| Redis rate limiting | Contract-tested, not live-certified | Optional test gated by `KLYRO_TEST_REDIS_URL` |
| In-memory password-reset tokens | Certified | Default security tests |
| Redis password-reset tokens | Contract-tested, not live-certified | Optional test gated by `KLYRO_TEST_REDIS_URL` |

In-memory state is process-local. Multi-process deployments must configure shared
backends for sessions, rate limits, cache, queues, and scheduler locks. See
[Scalability](../scalability/index.md).

## Frontend and API surface

| Capability | Status | Notes |
| --- | --- | --- |
| Jinja2 server-side views | Certified | Default view tests |
| HTMX response helpers | Certified | Unit tests |
| Alpine helpers | Certified | Unit tests |
| Vite manifest/dev integration | Certified with fixture assets | No real Node build is part of the default suite |
| React/Vue SPA consumption | Documented pattern | No framework-specific JavaScript test |
| OpenAPI 3.1 generation | Certified | Default API tests |
| Browser matrix | Not certified | No browser automation suite |

Node.js is a development/build dependency for Vite. No specific Node LTS version
is certified by this repository's tests.

## Public API compatibility

| Release line | Status |
| --- | --- |
| v0.1.0-v0.9.0 public APIs | Preserved through v1.0.0; no removals or renames |
| v1.0.0 public APIs | Stable; additive `klyro install`, compatibility docs, and reference applications |
| v1.0.0 | Stable release surface documented and tested |
| v1.1.0 | Additive JSON diagnostics and install fallback fix; stable |

Deprecations must be documented for at least one minor release before removal.
v1.1.0 introduces no new deprecations.

## What is explicitly not claimed

- Cross-framework performance superiority. Benchmarks are local Klyro component
  measurements, not comparative framework results.
- Zero vulnerabilities. `pip-audit` reports known advisories for the audited
  dependency set at the time of the run; absence of findings is not a guarantee.
- Certification of live PostgreSQL, MySQL, Redis, or S3 services.
- Production certification of any operating system, Python build, browser, or
  Node.js version outside the evidence above.

# Installation

Klyro is distributed as nine coordinated packages. Install the CLI for project
generation and runtime commands; it depends on the framework packages used by the
default skeleton.

```bash
pip install "klyro-cli==1.1.0"
```

## Requirements

- CPython 3.11 or 3.12 (certified by CI; 3.12 locally verified).
- Linux or Windows for the tested paths. macOS is not certified in this
  repository.
- SQLite through `aiosqlite` is included by `klyro-database`.

## Distributions

| Package | Import | Purpose |
| --- | --- | --- |
| `klyro-core` | `klyro` | Kernel, HTTP, routing, DI, providers |
| `klyro-cli` | `klyro_cli` | CLI and project generator |
| `klyro-database` | `klyro_database` | Async SQLAlchemy ORM and migrations |
| `klyro-infrastructure` | `klyro_infrastructure` | Cache, queues, events, storage, scheduler, observability |
| `klyro-security` | `klyro_security` | Authentication, sessions, tokens, RBAC, web security |
| `klyro-view` | `klyro_view` | Jinja2 views, assets, forms, HTML responses |
| `klyro-api` | `klyro_api` | Resources, pagination, OpenAPI |
| `klyro-vite` | `klyro_vite` | Optional Vite helpers |
| `klyro-testing` | `klyro_testing` | Test client, database harness, factories, diagnostics |

## Optional extras

```bash
pip install "klyro-database[postgres]"      # asyncpg
pip install "klyro-database[mysql]"         # aiomysql
pip install "klyro-infrastructure[redis]"   # Redis cache and locks
pip install "klyro-infrastructure[queue]"   # arq Redis queue
pip install "klyro-infrastructure[s3]"      # S3-compatible storage
pip install "klyro-infrastructure[otel]"    # OpenTelemetry tracing
pip install "klyro-security[redis]"         # shared sessions/rate limits/reset
```

Optional adapters are implemented but are not claimed as live-certified unless
their integration tests run against real services. See the
[compatibility matrix](../compatibility/index.md).

## Verify

```bash
klyro --version
klyro about
```

The version must be `1.1.0`. If a mixed package set is installed, upgrade all
Klyro distributions together.

## Next

- [Create your first application](index.md)
- [Upgrade from v0.9](../release/upgrade.md)
- [Troubleshooting](../troubleshooting/index.md)

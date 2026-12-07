# Database Compatibility Matrix

Klyro will not claim production certification for a driver until its integration
tests have run against a real service.

| Driver | Async driver | URL | Certified in default suite | Optional integration test |
| --- | --- | --- | --- | --- |
| SQLite | `aiosqlite` | `sqlite+aiosqlite:///...` | Yes | Always runs |
| PostgreSQL | `asyncpg` | `postgresql+asyncpg://...` | No | `KLYRO_TEST_POSTGRES_URL` |
| MySQL | `aiomysql` | `mysql+aiomysql://...` | No | `KLYRO_TEST_MYSQL_URL` |

The PostgreSQL/MySQL paths are implemented (URL normalization, driver validation,
engine creation, pooling, queries, relationships, schema/migration machinery),
but they are not certified in this environment because no live services are part
of the default test setup.

## Running optional tests

```bash
pip install "klyro-database[postgres]"
KLYRO_TEST_POSTGRES_URL="postgresql+asyncpg://user:password@localhost/test" \
  uv run pytest packages/klyro-database/tests/test_optional_drivers.py

pip install "klyro-database[mysql]"
KLYRO_TEST_MYSQL_URL="mysql+aiomysql://user:password@localhost/test" \
  uv run pytest packages/klyro-database/tests/test_optional_drivers.py
```

Tests skip when the URL is absent. If a URL is set but the optional driver is not
installed, the test fails with an install hint instead of silently passing.

No Docker is required by the framework; optional services are external to the
test suite.

## Driver notes

### SQLite

- Certified by CRUD, query, relationship, transaction, schema, migration, seeder,
  concurrency, and pool tests.
- `StaticPool` is used for in-memory databases.
- Foreign keys and WAL/busy timeout PRAGMAs are enabled by the manager.
- SQLite has limited `ALTER TABLE` and transactional DDL support; schema changes
  use Alembic batch mode where required.

### PostgreSQL

- Uses `asyncpg` with pool pre-ping and `command_timeout`.
- Transactional DDL is generally supported.
- Requires a live service for certification; default tests skip.

### MySQL

- Uses `aiomysql`.
- DDL is generally auto-committing; failed multi-step migrations can be partial.
- No portable automatic statement timeout; configure service-specific
  timeouts through `connect_args`.
- Requires a live service for certification; default tests skip.

## Out of scope for the database layer

- Synchronous database drivers.
- Database session sharing across requests.
- Automatic schema synchronisation without migrations.
- Connection failover/clustering beyond multiple named connections.

Authentication, queues, caches, schedulers, and views are provided by separate
Klyro packages; see [index.md](../index.md).

# Database Configuration and Connections

Klyro's database layer lives in `klyro-database` and uses SQLAlchemy 2.x async
engines. `klyro-core` has no database dependency.

## Configuration

`config/database.py` defines the `database` namespace:

```python
CONFIG = {
    "default": "default",
    "connections": {
        "default": {
            "url": os.getenv(
                "DATABASE_URL",
                "sqlite+aiosqlite:///database/database.sqlite",
            ),
            "echo": os.getenv("DB_ECHO", "false"),
            "pool_size": os.getenv("DB_POOL_SIZE", "5"),
            "max_overflow": os.getenv("DB_MAX_OVERFLOW", "10"),
            "pool_timeout": os.getenv("DB_POOL_TIMEOUT", "30"),
            "pool_recycle": os.getenv("DB_POOL_RECYCLE", "1800"),
            "query_timeout": os.getenv("DB_QUERY_TIMEOUT", "30"),
        },
        "analytics": {
            "url": os.getenv("ANALYTICS_DATABASE_URL", "sqlite+aiosqlite:///analytics.db"),
        },
    },
    "health_check_on_startup": os.getenv("DB_HEALTH_CHECK", "false"),
}
```

Validated settings are Pydantic models:

- `DatabaseConfig`: default connection and named connection map.
- `ConnectionConfig`: normalized URL, echo, pool and timeout settings, extra
  connect arguments.
- Flat v0.2-style `{"url": ...}` mappings are accepted as a single `default`
  connection.

URLs are normalized to async drivers:

| Input | Normalized |
| --- | --- |
| `sqlite:///file.db` | `sqlite+aiosqlite:///file.db` |
| `postgresql://...` | `postgresql+asyncpg://...` |
| `mysql://...` | `mysql+aiomysql://...` |

Synchronous-only drivers such as `postgresql+psycopg` are rejected explicitly.

## Creating a manager

```python
from klyro_database import DatabaseManager

manager = DatabaseManager.from_config(config, environment=environment)
await manager.start()
try:
    async with manager.transaction() as session:
        ...
finally:
    await manager.close()
```

`start()` validates installed drivers, eagerly creates configured engines, and
optionally runs startup health checks. It does not open sessions.

## Named connections

```python
async with manager.session("analytics") as session:
    ...
async with manager.transaction("analytics") as session:
    ...
```

Engines, pools, and session factories are lazy and instance-local. A manager
never shares one session across requests or tasks.

## Health checks

```python
result = await manager.health_check("default")
if not result.healthy:
    print(result.connection, result.driver, result.error)

results = await manager.health_check_all()
```

Health checks execute `SELECT 1`. Error details expose the exception type, not
connection URLs or credentials.

Set `database.health_check_on_startup` to true for fail-fast startup through
`DatabaseServiceProvider`.

## Pooling and timeouts

Configured pool options are passed to SQLAlchemy. SQLite in-memory databases use
`StaticPool`; file SQLite and other drivers use the configured queue pool.
`pool_pre_ping=True` is always enabled.

Query timeout mapping:

- SQLite: `timeout` connect argument (lock/busy timeout).
- PostgreSQL/asyncpg: `command_timeout`.
- MySQL/aiomysql: no portable automatic statement timeout; configure
  driver-specific timeouts through `connect_args`.

MySQL does not have one portable statement-timeout setting.

Pool exhaustion is surfaced as `PoolExhaustedError` by sessions and the query
builder.

## Application lifecycle

```python
from klyro_database import DatabaseServiceProvider

application.register_provider(DatabaseServiceProvider)
```

The provider:

1. Creates a manager from `application.config`.
2. Registers it as a container instance (`DatabaseManager`).
3. Starts engines during provider boot.
4. Registers an async shutdown hook that disposes all engines.

Sessions are intentionally not container singletons.

## Request usage

```python
from klyro import Request
from klyro_database import DatabaseManager


@app.get("/notes")
async def notes(manager: DatabaseManager) -> list[dict[str, object]]:
    async with manager.session() as session:
        rows = await session.query(Note).get()
        return [row.to_dict() for row in rows]
```

Use `manager.transaction()` when the request owns commit/rollback for writes.

## Security

- URLs are redacted in repr/config diagnostics.
- Never enable `echo=True` in production; SQLAlchemy echo logs statements and
  parameters.
- Use parameterized query-builder predicates, not raw SQL strings.
- Do not include credentials in errors, logs, docs, or committed `.env` files.
- Optional drivers are installed through extras:

```bash
pip install "klyro-database[postgres]"
pip install "klyro-database[mysql]"
```

See [database compatibility](database-compatibility.md) for verified status.

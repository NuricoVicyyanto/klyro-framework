# klyro-database

Klyro's async database engine, ORM convenience layer, query builder, schema
builder, Alembic migrations, and seeding foundation.

```python
from klyro_database import DatabaseManager, Model
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column


class User(Model):
    __tablename__ = "users"
    name: Mapped[str] = mapped_column(String(255))


async with manager.transaction() as db:
    user = await db.query(User).create(name="Ada")
```

SQLite (`sqlite+aiosqlite`) is certified by the default test suite. PostgreSQL
and MySQL driver paths use `asyncpg` and `aiomysql` respectively; those drivers
are verified only when optional integration tests run against live services.

See the repository documentation for configuration, models, queries,
relationships, migrations, transactions, seeding, and compatibility details.

Licensed under the MIT License.

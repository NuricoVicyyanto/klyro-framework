# Schema Builder

`SchemaBuilder` provides an async schema API translated through SQLAlchemy and
Alembic operations. It is useful for tooling and controlled operations; use
migrations for production schema history.

## Tables

```python
from sqlalchemy import Column, Integer, String
from klyro_database import SchemaBuilder

schema = SchemaBuilder(manager)

await schema.create_table(
    "notes",
    Column("id", Integer, primary_key=True),
    Column("title", String(255), nullable=False),
)

await schema.drop_table("notes")
```

- `create_table(..., if_not_exists=True)` is available.
- `drop_table(..., if_exists=True)` is available.
- Column definitions are SQLAlchemy `Column` objects; no second schema DSL.

## Columns and indexes

```python
await schema.add_column("notes", Column("body", String, nullable=True))
await schema.drop_column("notes", "body")

await schema.create_index("ix_notes_title", "notes", ["title"], unique=True)
await schema.drop_index("ix_notes_title", "notes")
```

SQLite alterations use Alembic batch mode so supported column changes can rebuild
the table safely within the operation.

## Keys and constraints

```python
await schema.add_foreign_key(
    "fk_notes_author",
    "notes",
    ["author_id"],
    referent_table="authors",
    referent_columns=["id"],
    ondelete="CASCADE",
)

await schema.add_unique_constraint("uq_notes_slug", "notes", ["slug"])
```

Foreign keys and unique constraints use Alembic operations and batch mode on
SQLite.

## Alteration context

```python
async with schema.alter_table("notes") as alteration:
    await alteration.add_column(Column("summary", String, nullable=True))
    await alteration.create_index("ix_notes_summary", ["summary"])
```

All operations in one context run on one database transaction/connection, subject
to database DDL behavior.

## Identifier safety

Table, column, index, and constraint names must be unqualified identifiers:
letters, digits, and underscores, starting with a letter or underscore. SQLAlchemy
quotes identifiers. Schema-qualified names are not accepted by this API in
v0.3.0.

## Database limitations

- **SQLite**: limited `ALTER TABLE` support; batch mode is used, but complex
  table rebuilds can be restrictive. Test schema changes against a copy.
- **PostgreSQL**: most DDL is transactional, so a failed operation can roll back.
- **MySQL**: DDL auto-commits; a failed multi-step alteration may leave partial
  schema changes. Back up and review.
- Schema changes performed directly are not recorded in Alembic history. Prefer
  migrations for deployable schema evolution.

See [database compatibility](database-compatibility.md).

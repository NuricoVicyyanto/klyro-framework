# ORM Models

Klyro models are SQLAlchemy 2.x declarative models. There is no second mapping or
persistence engine.

## Defining a model

```python
from klyro_database import Model
from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column


class Note(Model):
    __tablename__ = "notes"

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str | None] = mapped_column(String, nullable=True)
    published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
```

`Model` provides:

- `id`: integer primary key, autoincrementing.
- `created_at`: UTC timestamp, defaulted server-side and client-side.
- `updated_at`: UTC timestamp updated on ORM updates.

Override `id` in a subclass when a UUID or another primary key is required.

## Columns and constraints

Use SQLAlchemy directly:

```python
from sqlalchemy import ForeignKey, UniqueConstraint


class Account(Model):
    __tablename__ = "accounts"
    __table_args__ = (UniqueConstraint("email", name="uq_accounts_email"),)

    email: Mapped[str] = mapped_column(String(255), nullable=False)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
```

This preserves SQLAlchemy behavior for:

- primary keys
- unique constraints
- nullability
- defaults and server defaults
- indexes
- foreign keys
- column types and database dialects

## Registration

All concrete models share `Base.metadata` and SQLAlchemy's declarative registry.

```python
from klyro_database import Base, registered_models

Base.metadata.tables
registered_models()
```

`database/migrations/env.py` imports every module under `app.models`, so
`make:migration` can autogenerate changes without manually maintaining a model
list.

The generated `make:model` command writes a model with a `name` field and a
pluralized table name. Edit the generated class for the real schema.

## Serialization

```python
note.to_dict()
note.to_dict(include={"id", "title"})
note.to_dict(exclude={"created_at", "updated_at"})
```

`to_dict()` serializes mapped columns only. Relationships are never loaded
implicitly, preventing accidental N+1 queries and `MissingGreenlet` failures.
Datetimes are ISO strings; decimals, UUIDs, enums, bytes, and nested values are
converted to JSON-safe forms.

For API projections, prefer `QueryBuilder.select(...)` instead of loading full
models.

## Relationships

Relationship helpers are documented in [relationships.md](relationships.md).
Relationship attributes do not appear in `to_dict()`; build explicit API
payloads when related data is required.

## Migrations

```bash
klyro make:model Note
klyro make:migration create_notes_table
klyro migrate
```

See [migrations.md](migrations.md).

## Limitations

- Models are bound to the shared SQLAlchemy metadata registry for the process.
  Tests that define models should use unique table names.
- Klyro does not implement active-record magic beyond the query helper; use the
  query builder or SQLAlchemy sessions directly.
- Eager-loading strategy defaults to `selectin`; choose `raise` in strict tests
  to detect accidental lazy access.

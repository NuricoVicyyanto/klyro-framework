# Relationships and Eager Loading

Klyro relationship helpers wrap SQLAlchemy `relationship`. SQLAlchemy remains the
mapping engine.

## Helpers

```python
from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column
from klyro_database import Model, belongs_to, has_many, has_one, many_to_many


class User(Model):
    __tablename__ = "users"
    name: Mapped[str] = mapped_column(String(100))

    posts: Mapped[list["Post"]] = has_many("Post", back_populates="user")
    profile: Mapped["Profile"] = has_one("Profile", back_populates="user")


class Post(Model):
    __tablename__ = "posts"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(200))

    user: Mapped[User] = belongs_to("User", back_populates="posts")
    tags: Mapped[list["Tag"]] = many_to_many(
        "Tag",
        secondary="post_tags",
        back_populates="posts",
    )
```

| Helper | Cardinality |
| --- | --- |
| `belongs_to` | many-to-one |
| `has_one` | one-to-one |
| `has_many` | one-to-many |
| `many_to_many` | many-to-many with `secondary` |

Each helper accepts `back_populates`, `foreign_keys`, a `load` strategy, and
additional SQLAlchemy relationship arguments.

## Loading strategies

Accepted `load` values:

- `selectin` (default) — batched eager loading, avoids N+1.
- `joined`
- `subquery`
- `select`
- `raise` — fail on accidental lazy access (useful in tests).
- `noload`

The default `selectin` strategy means common relationship access does not trigger
one query per parent. Explicit nested eager loading is still recommended for
multi-level graphs.

## Explicit eager loading

```python
async with manager.session() as session:
    authors = await session.query(Author).eager_load("posts.tags").get()
```

`eager_load` accepts dotted relationship paths and applies SQLAlchemy
`selectinload`. You can also attach SQLAlchemy loader options:

```python
from sqlalchemy.orm import joinedload

authors = await session.query(Author).with_options(joinedload(Author.profile)).get()
```

## N+1 guidance

- Keep relationship defaults eager (`selectin`) unless there is a measured reason
  to lazy load.
- Use `eager_load("posts.tags")` for nested data needed together.
- Use `load="raise"` in tests to detect accidental lazy access.
- Do not serialize relationships implicitly. `Model.to_dict()` returns mapped
  columns only; build explicit payloads for related data.
- Prefer projections for list APIs that only need a few columns.

## Many-to-many

```python
post.tags.append(tag)
```

The secondary table can be a `Table` object or mapped table name. Define
constraints and foreign keys with SQLAlchemy.

## Limitations

- Async lazy loading outside an active session context is not supported; eager
  load or query within the session.
- Relationship mutation requires an active session for persistence.
- `to_dict()` does not recursively serialize relationships.
- Klyro does not generate relationship migrations automatically beyond Alembic
  metadata autogeneration; review generated migrations.

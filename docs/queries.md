# Query Builder

The query builder is a thin, typed convenience layer over SQLAlchemy `select`,
`update`, and `delete`. It uses SQLAlchemy expressions for predicates and binds
all values as parameters.

## Sessions and transactions

```python
async with manager.transaction() as session:
    note = await session.query(Note).create(title="First")

async with manager.session() as session:
    notes = await session.query(Note).get()
```

`manager.transaction()` commits on success and rolls back on failure.
`manager.session()` closes the session; uncommitted work is rolled back.
Query-builder writes flush but never commit.

## API

| Method | Behavior |
| --- | --- |
| `select(*entities)` | Set a projection; defaults to the model |
| `where(*conditions)` | AND SQLAlchemy predicate expressions |
| `or_where(*conditions)` | OR a predicate group with the current filter |
| `where_in(column, values)` | Parameterized `IN`; empty values match nothing |
| `where_null(column, is_null=True)` | `IS NULL` / `IS NOT NULL` |
| `order_by(column, direction="asc")` | Validated mapped column and direction |
| `limit(n)` / `offset(n)` | Non-negative pagination |
| `eager_load(*paths)` | `selectinload` relationship paths |
| `with_options(*loaders)` | Attach SQLAlchemy loader options |
| `first()` | First selected result or `None` |
| `get()` | All selected results |
| `find(pk)` | One model by primary key |
| `count()` | Count matching rows |
| `exists()` | Whether a matching row exists |
| `create(**values)` | Insert, flush, refresh, return model |
| `update(**values)` | Bulk update, return affected count |
| `delete()` | Bulk delete, return affected count |

## Examples

```python
async with manager.session() as session:
    active = (
        await session.query(Note)
        .where(Note.published.is_(True))
        .where_in(Note.id, [1, 2, 3])
        .order_by(Note.created_at, direction="desc")
        .limit(20)
        .get()
    )
    total = await session.query(Note).where(Note.published.is_(True)).count()
    exists = await session.query(Note).where(Note.title == "First").exists()
    first = await session.query(Note).order_by(Note.id).first()
    found = await session.query(Note).find(1)
```

Filter semantics:

```python
session.query(User).where(User.active.is_(True)).or_where(User.admin.is_(True))
# active OR admin

session.query(User).where(User.active.is_(True)).or_where(User.admin.is_(True)).where(
    User.deleted_at.is_(None)
)
# (active OR admin) AND deleted_at IS NULL
```

## Parameterization and identifiers

Predicates must be SQLAlchemy expressions:

```python
Note.title == user_input
```

Raw strings are rejected by `where()`. Strings are accepted only for mapped
columns in `order_by`, `where_in`, and `where_null`; unknown identifiers raise
`QueryError`. Update/create keys are validated against the model's mapped column
attributes.

## Projections and return types

- Default model query: `get()` returns a list of model instances.
- Single-entity/column projection: `get()` returns a list of scalar values.
- Multi-entity projection: `get()` returns SQLAlchemy row objects.

```python
titles = await session.query(Note).select(Note.title).order_by(Note.title).get()
rows = await session.query(Note).select(Note.id, Note.title).get()
```

`find()` always returns a model. `count()` applies filters but ignores
projection, ordering, limit, and offset. `update()` and `delete()` apply the
current filters; an update/delete without a filter affects the whole table.

## Writes and constraints

```python
async with manager.transaction() as session:
    note = await session.query(Note).create(title="First")
    changed = await session.query(Note).where(Note.id == note.id).update(title="Updated")
    removed = await session.query(Note).where(Note.id == note.id).delete()
```

Constraint violations raise `ConstraintError`. Pool timeouts raise
`PoolExhaustedError`. General query failures raise `QueryError` with the original
exception preserved as the cause.

## Eager loading

```python
authors = await session.query(Author).eager_load("posts.tags").get()
```

Default relationship strategies are `selectin`. Use `eager_load` for nested paths
and read [relationships.md](relationships.md) for N+1 guidance.

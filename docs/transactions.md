# Sessions and Transactions

Klyro creates explicit async sessions from named connections. There is no global
session and no session shared across concurrent requests.

## Session context

```python
async with manager.session() as session:
    notes = await session.query(Note).get()
```

The session is closed on exit. Uncommitted work is rolled back by SQLAlchemy.

## Transaction context

```python
async with manager.transaction() as session:
    await session.query(Note).create(title="First")
```

Commit occurs on clean exit; any exception rolls back the transaction and is
re-raised.

## Manual control

```python
async with manager.session() as session:
    await session.begin()
    await session.query(Note).create(title="Manual")
    await session.commit()
```

Also available: `rollback()`.

## Nested transactions

```python
async with manager.session() as session:
    async with session.transaction():
        await session.query(Note).create(title="Outer")
        try:
            async with session.transaction(nested=True):
                await session.query(Note).create(title="Nested")
                raise RuntimeError("rollback savepoint")
        except RuntimeError:
            pass
        await session.query(Note).create(title="After")
```

Nested transactions use savepoints where the database supports them. They require
an active outer transaction.

## Invalid state handling

- Beginning a second non-nested transaction raises `TransactionError`.
- Nested transactions without an outer transaction raise `TransactionError`.
- Reusing a closed session raises `TransactionError`.
- Failed writes should be allowed to leave the transaction context so rollback can
  restore a consistent session state.

## Per-request usage

```python
@app.get("/notes")
async def notes(manager: DatabaseManager) -> list[dict[str, object]]:
    async with manager.session() as session:
        return [note.to_dict() for note in await session.query(Note).get()]
```

For writes owned by one request:

```python
async with manager.transaction() as session:
    ...
```

Every call creates a distinct `AsyncSession`. Concurrent requests cannot share a
session accidentally.

## Concurrency and pools

- Each session checks out its own pooled connection as needed.
- Pool sizing/timeouts are configured in `config/database.py`.
- Pool exhaustion raises `PoolExhaustedError`.
- SQLite uses `StaticPool` for in-memory databases and a queue pool for file
  databases; concurrent SQLite writes are still serialized by SQLite.

## Related

- [Queries](queries.md)
- [Database configuration](database.md)

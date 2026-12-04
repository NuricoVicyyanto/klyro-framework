# Seeders and Factories

## Database seeders

```python
from klyro_database import DatabaseSeeder


class NoteSeeder(DatabaseSeeder):
    async def run(self) -> None:
        await self.session.query(Note).create(title="Seeded note")
```

Seeders receive an explicit `DatabaseSession`. `self.session.call(...)` runs
another seeder with the same session and transaction.

## Discovery and execution

Seeders live in `database/seeders`:

```bash
klyro db:seed
klyro db:seed --seeder NoteSeeder
klyro db:seed --connection analytics
```

Discovery imports package modules, collects directly defined `DatabaseSeeder`
subclasses, and sorts them deterministically. All seeders in one run share a
single transaction: a failure rolls back the entire run.

Python API:

```python
from klyro_database import SeederRunner, discover_seeders

runner = SeederRunner(manager)
await runner.run(discover_seeders("database.seeders"))
```

If no seeders exist, the CLI prints `No seeders discovered.` and exits
successfully.

## Factories

```python
from klyro_database import Factory


class NoteFactory(Factory[Note]):
    model = Note

    def definition(self, sequence: int) -> dict[str, object]:
        return {
            "title": f"Note {sequence}",
            "published": self.random.choice([True, False]),
        }
```

Usage:

```python
factory = NoteFactory(seed=42).times(3).state(published=True)
models = factory.make()
async with manager.transaction() as session:
    rows = await factory.create(session)
```

Properties:

- Deterministic sequence numbers.
- Seeded `random.Random` for reproducible values.
- Persistent state overrides via `state()`.
- Batch count via `times()`.
- `make()` returns unpersisted models.
- `create()` inserts/flushes in the supplied session; it does not commit.
- Creating through an outer transaction is recommended for test isolation.

## Limitations

- There is no automatic `make:seeder` or `make:factory` command in v0.3.0.
- Seeder discovery is package-based and non-recursive.
- Factories have no Faker integration.
- Seeders are not executed automatically by migrations or application startup.

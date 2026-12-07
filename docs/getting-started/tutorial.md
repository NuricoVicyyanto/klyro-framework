# First Application Tutorial

This tutorial builds a small note-taking API with a database, migration, tests,
and a diagnostics pass. It uses only documented commands and APIs.

## 1. Create the project

```bash
klyro new notes
cd notes
klyro install
```

The generated application already has a working landing page. Confirm it:

```bash
klyro serve
```

Open <http://127.0.0.1:8000>, then stop the server with `Ctrl+C`.

## 2. Inspect routes

```bash
klyro route:list
```

You should see the generated `GET /`, `GET /api`, health routes, `POST /echo`, and
`GET /hello/{name}`.

## 3. Create a model

```bash
klyro make:model Note
```

Edit `app/models/note.py`:

```python
from __future__ import annotations

from klyro_database import Model, String, mapped_column


class Note(Model):
    __tablename__ = "notes"

    title: str = mapped_column(String(120), nullable=False)
    body: str = mapped_column(String(2000), nullable=False, default="")
```

## 4. Create and run a migration

```bash
klyro make:migration create_notes_table
klyro migrate
klyro migrate:status
```

The migration is generated from the imported models under `app/models`.

## 5. Add a controller

```bash
klyro make:controller NoteController
```

Edit `app/controllers/note_controller.py`:

```python
from __future__ import annotations

from klyro import Controller, JSONResponse, Request
from klyro_database import DatabaseManager

from app.models.note import Note


class NoteController(Controller):
    def __init__(self, database: DatabaseManager) -> None:
        self.database = database

    async def index(self) -> JSONResponse:
        async with self.database.session() as session:
            notes = await session.query(Note).get()
        return self.json({"notes": [{"id": note.id, "title": note.title} for note in notes]})

    async def store(self, request: Request) -> JSONResponse:
        payload = request.json()
        async with self.database.transaction() as session:
            note = await session.query(Note).create(
                title=str(payload["title"]),
                body=str(payload.get("body", "")),
            )
        return self.json({"id": note.id, "title": note.title})
```

Register the routes in `routes/web.py`:

```python
from app.controllers.note_controller import NoteController

app.controller_action("GET", "/notes", NoteController, "index", name="notes.index")
app.controller_action("POST", "/notes", NoteController, "store", name="notes.store")
```

## 6. Exercise the API

```bash
klyro serve
```

```bash
curl -X POST http://127.0.0.1:8000/notes \
  -H "Content-Type: application/json" \
  -d '{"title":"First note","body":"Hello Klyro"}'
curl http://127.0.0.1:8000/notes
```

## 7. Add tests

Create `tests/test_notes.py`:

```python
from __future__ import annotations

import httpx

from bootstrap.app import app


async def test_notes_round_trip() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        created = await client.post("/notes", json={"title": "Test", "body": "Body"})
        listed = await client.get("/notes")

    assert created.status_code == 200
    assert created.json()["title"] == "Test"
    assert any(note["title"] == "Test" for note in listed.json()["notes"])
```

Run:

```bash
klyro test
```

## 8. Diagnose

```bash
klyro doctor
klyro config:check
klyro route:list
```

`doctor` reports missing optional services as warnings, not failures. For a
production-like check, use `klyro config:check --strict` and
`klyro doctor --production`.

## Next

- [Routing](../routing/index.md)
- [Controllers](../controllers/index.md)
- [Database](../database/index.md)
- [Migrations](../migrations/index.md)
- [Testing](../testing/index.md)

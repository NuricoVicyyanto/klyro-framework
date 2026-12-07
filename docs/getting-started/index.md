# Getting Started

Klyro 1.0.0 requires Python 3.11 or newer. The recommended workflow uses
[uv](https://docs.astral.sh/uv/) for dependency isolation.

## Install the CLI

From a package index:

```bash
pip install "klyro-cli==1.0.0"
klyro --version
```

From a source checkout:

```bash
git clone https://github.com/NuricoVicyyanto/klyro-framework.git
cd klyro-framework
uv sync
uv run klyro --version
```

`klyro-cli` installs the framework distributions it needs. Optional drivers and
services are separate extras; see [Installation](../getting-started/installation.md).

## Create an application

```bash
klyro new hello-world
cd hello-world
klyro install
klyro serve
```

Open <http://127.0.0.1:8000>. The generated application includes a landing page,
JSON endpoint, request observability, SQLite database, health endpoints, and a
small test suite.

## Inspect the project

```bash
klyro route:list
klyro doctor
```

`route:list` prints method, path, name, and handler. `doctor` checks Python,
dependencies, configuration, database, cache, queue, storage, and production
warnings.

## Add a page

```bash
klyro make:controller PageController
```

Register the controller action in `routes/web.py`:

```python
from app.controllers.page_controller import PageController

app.controller_action("GET", "/about", PageController, "index", name="about")
```

Handlers receive `Request`, path parameters, and injected services. Return a
`Response`, `JSONResponse`, `HTMLResponse`, redirect, or a plain mapping.

## Add a model and migration

```bash
klyro make:model Note
klyro make:migration create_notes_table
klyro migrate
klyro migrate:status
```

Models live in `app/models`; migrations live in `database/migrations`. Seeding is
available through `klyro db:seed`.

## Run tests and diagnostics

```bash
klyro test
klyro doctor
klyro config:check
```

The generated project uses pytest and HTTPX ASGI transport, so tests do not start
a network server.

## Next steps

- [First application tutorial](tutorial.md)
- [Fundamentals](../fundamentals/index.md)
- [Routing](../routing/index.md)
- [Controllers](../controllers/index.md)
- [Database](../database/index.md)
- [Deployment](../deployment/index.md)

# klyro-core

The Klyro framework kernel: ASGI application, HTTP abstractions, routing,
middleware, configuration, environments, controllers, service providers,
dependency injection, and exceptions.

```python
from klyro import Application, Controller, JSONResponse


class HomeController(Controller):
    async def index(self) -> JSONResponse:
        return self.json({"message": "Hello from Klyro!"})


app = Application()
app.controller("/", HomeController, only=("index",))
```

`klyro-core` has no dependency on a server implementation. The application is a
plain ASGI callable and can be served by Uvicorn or any other ASGI server.

v0.3.0 preserves the v0.1.0/v0.2.0 core APIs. Database functionality lives in
the separate `klyro-database` package, keeping the kernel free of SQLAlchemy and
Alembic.

See the [repository README](../../README.md),
[architecture documentation](../../docs/framework/architecture.md), and developer guides
for full documentation.

Licensed under the MIT License.

# Controllers

Controllers group HTTP actions and receive dependencies through the application's
container.

```python
from klyro import Controller, JSONResponse, Request
from klyro_database import DatabaseManager


class UserController(Controller):
    def __init__(self, database: DatabaseManager) -> None:
        self.database = database

    async def index(self) -> JSONResponse:
        return self.json({"users": []})

    async def show(self, user_id: int) -> JSONResponse:
        return self.json({"id": user_id})

    async def store(self, request: Request) -> JSONResponse:
        payload = request.json()
        return self.json({"created": payload}, status_code=201)
```

## Registration

```python
app.controller_action("GET", "/users", UserController, "index", name="users.index")
app.controller_action("GET", "/users/{user_id:int}", UserController, "show", name="users.show")
app.controller_action("POST", "/users", UserController, "store", name="users.store")
```

Controllers are resolved once at registration through the existing container.
Constructor injection supports services, configuration, the database manager, view
engine, and other registered dependencies.

## Handler injection

Actions may receive:

- `Request`
- path parameters by name (`user_id: int`)
- registered services by type
- default values

Return a `Response`, `JSONResponse`, `HTMLResponse`, redirect, mapping, or string.
Helpers: `self.json()`, `self.text()`, `self.no_content()`, and `self.redirect()`.

## Generate

```bash
klyro make:controller UserController
```

See [Routing](../routing/index.md) and the deep
[controller guide](../framework/controllers.md).

# Routing

Routes map an HTTP method and path to a handler or controller action.

## Decorators

```python
from klyro import Application, JSONResponse

app = Application()


@app.get("/")
async def home() -> JSONResponse:
    return JSONResponse({"ok": True})


@app.get("/users/{user_id:int}")
async def user(user_id: int) -> JSONResponse:
    return JSONResponse({"id": user_id})
```

`get`, `post`, `put`, `patch`, `delete`, `head`, and `options` are available.
Path parameters use `{name}` or typed `{name:int}` syntax.

## Named routes

```python
@app.get("/users/{user_id:int}", name="users.show")
async def show(user_id: int) -> JSONResponse:
    return JSONResponse({"id": user_id})


url = app.url_for("users.show", user_id=7)
assert url == "/users/7"
```

## Controllers

```python
app.controller_action("GET", "/", HomeController, "index", name="home")
```

Conventional actions are `index`, `show`, `store`, `update`, and `destroy`.
Explicit action names are supported through `controller_action`.

## Errors

- Unknown path: `404` with `{"detail": "Not Found"}` by default.
- Known path, wrong method: `405` with an `Allow` header.
- Duplicate route registration: `RouteConflictError`.

## Inspect

```bash
klyro route:list
klyro debug:routes
```

Registration order is preserved for static/dynamic conflicts. Static routes are
indexed for fast matching. See [Controllers](../controllers/index.md) and
[CLI](../framework/cli.md).

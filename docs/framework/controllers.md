# Controllers

Controllers provide a class-based layer over Klyro's existing router and
dependency container. They do not introduce a second routing or injection
system.

## Defining a controller

```python
from klyro import Controller, JSONResponse, Request


class UserController(Controller):
    def __init__(self, users: UserService) -> None:
        self.users = users

    async def index(self, request: Request) -> JSONResponse:
        return self.json({"users": self.users.all()})

    async def show(self, request: Request, id: str) -> JSONResponse:
        return self.json({"id": id})
```

Controllers are resolved once at registration through the application
container. Constructor dependencies therefore use the same container and
lifetimes as every other service. Action methods use the same handler injection
as function routes:

1. A `Request`-annotated parameter receives the current request.
2. A parameter matching a route parameter name receives the converted path
   value.
3. Other annotated parameters are resolved from the container.
4. Parameters with defaults fall back to the default when resolution fails.

Both synchronous and asynchronous actions are supported. Synchronous actions
run in a worker thread so the event loop is not blocked.

## Registering conventional actions

```python
app.controller("users", UserController)
```

| Action | Method | Path |
| --- | --- | --- |
| `index` | GET | `/users` |
| `show` | GET | `/users/{id}` |
| `store` | POST | `/users` |
| `update` | PUT, PATCH | `/users/{id}` |
| `destroy` | DELETE | `/users/{id}` |

Only methods that exist on the controller are registered. Use `only` or
`exclude` to filter the convention:

```python
app.controller("users", UserController, only=("index", "show"))
app.controller("users", UserController, exclude=("destroy",))
```

`app.controller(...)` returns the resolved controller instance. The root prefix
is supported:

```python
app.controller("/", HomeController, only=("index",))
```

## Custom actions

```python
app.controller_action("GET", "/hello/{name}", UserController, "greet")
```

Pass a name to preserve route metadata:

```python
app.controller_action("GET", "/", HomeController, "index", name="home")
```

Route path parameters use the normal router converters:

```python
app.controller_action("GET", "/items/{item_id:int}", ItemController, "show")
```

## Response helpers

`Controller` provides:

- `self.json(content, status_code=200, headers=None)`
- `self.text(content, status_code=200, headers=None)`
- `self.no_content(headers=None)` — 204
- `self.redirect(location, status_code=302, headers=None)`

`RedirectResponse` accepts 3xx status codes and sets the `Location` header.

## Errors

Invalid controller types, unknown conventions, and explicitly requested actions
that do not exist raise `ControllerError` during registration. Duplicate routes
raise `RouteConflictError` from the router.

## Limitations

- Controller instances are created once per registration, not once per request.
  Keep request-specific data in `request.state`, not controller instance state.
- Resource controllers do not auto-name routes. Name explicit actions with
  `controller_action(..., name="users.show")` and use `url_for()`/`url()` for
  generation.
- Controllers must subclass `Controller`; duck-typed controller classes are
  rejected explicitly.

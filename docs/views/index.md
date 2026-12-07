# Views

`klyro-view` wraps Jinja2 and integrates with the existing HTTP pipeline.

```python
from klyro import Controller, Request
from klyro_view import HTMLResponse, ViewEngine


class PageController(Controller):
    def __init__(self, views: ViewEngine) -> None:
        self.views = views

    async def index(self, request: Request) -> HTMLResponse:
        return self.views.render("pages/home.html", {"title": "Home"}, request=request)
```

Templates support inheritance, includes, components, filters, globals,
extensions, autoescaping, development reload, and production caching. Named routes
are available through `url()`; static assets through `asset()`.

## Errors

`ErrorPages` negotiates HTML versus JSON, supports custom status templates, and
suppresses internal details in production 500 responses.

## Forms and flash

`Form` uses Pydantic and the existing request parser. Old input and flash messages
are session-backed. CSRF tokens are available in templates with `csrf_token()`.

## Commands

```bash
klyro make:view users/index
klyro view:clear
```

See the full [view guide](../frontend/views.md) and
[forms](../frontend/forms.md).

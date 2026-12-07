# Views and Templates

`klyro-view` is Klyro's server-side rendering package. It wraps Jinja2 with a
small Klyro-facing API, keeps Jinja2 out of `klyro-core`, escapes HTML by
default, and integrates with controllers, routing, CSRF, sessions, assets, and
error handling.

```bash
pip install klyro-view
```

## Configuration

```python
# config/view.py
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

CONFIG = {
    "base_path": str(BASE_DIR),
    "template_dirs": ("resources/views",),
    "auto_reload": True,
    "cache_templates": False,
    "cache_dir": "storage/framework/views",
    "autoescape": True,
    "strict_undefined": False,
    "extensions": (),
}
```

Production should set `auto_reload=False` and `cache_templates=True`. The
generated project already applies those values through `ENVIRONMENTS`.

## Rendering from a controller

```python
from klyro import Controller, Request
from klyro_view import ViewEngine


class HomeController(Controller):
    def __init__(self, views: ViewEngine) -> None:
        self.views = views

    async def index(self, request: Request):
        return self.views.render(
            "pages/home.html",
            {"title": "Welcome to Klyro"},
            request=request,
        )
```

The return value is an `HTMLResponse`, so it participates in the normal response
pipeline. `View.render(...)` is also available through the configured default
engine, and `View.use(engine)` binds an engine to a context.

## Template organization

```text
resources/views/
├── layouts/
│   └── app.html
├── pages/
│   ├── home.html
│   └── users/
│       └── index.html
├── components/
│   └── badge.html
└── errors/
    ├── 404.html
    └── 500.html
```

Layouts use inheritance:

```html
<!-- layouts/app.html -->
<!doctype html>
<html>
<head>
  <title>{% block title %}{{ app_name }}{% endblock %}</title>
</head>
<body>{% block content %}{% endblock %}</body>
</html>
```

```html
<!-- pages/home.html -->
{% extends "layouts/app.html" %}
{% block title %}Home{% endblock %}
{% block content %}
  <h1>Hello {{ name }}</h1>
{% endblock %}
```

Includes and components:

```html
{% include "components/badge.html" %}
```

`components/badge.html` receives the current context. Pass component data through
the render context; avoid relying on global mutable state.

## Escaping and safety

Autoescaping is enabled for `.html`, `.htm`, `.xml`, and `.svg` templates and
cannot be disabled. Never pass untrusted input through `|safe`. If an application
needs trusted HTML, keep the trusted conversion at the boundary where it is
produced.

`strict_undefined=True` makes missing template variables fail instead of rendering
empty strings. This is useful in tests and production for catching template
mistakes.

## Filters, globals, and extensions

```python
engine.add_filter("initials", lambda name: "".join(part[0] for part in name.split()))
engine.add_global("support_email", "help@example.com")
engine.add_extension("jinja2.ext.do")
```

Extensions must be valid Jinja2 extension import paths. Klyro does not expose a
custom template language.

## URL helpers

Named routes are registered with `name=`:

```python
app.controller_action("GET", "/users/{id:int}", UserController, "show", name="users.show")
```

```html
<a href="{{ url('users.show', id=user.id) }}">Profile</a>
```

`url()` raises a predictable `RouteError` for unknown names, missing parameters,
or invalid integer parameters. The exception is wrapped as `TemplateRenderError`
when it occurs during rendering. `current_route` and `route_is("users.show")`
are available in templates.

## Assets

`asset('css/app.css')` resolves through the asset manager and manifest. See
[assets.md](assets.md).

## CSRF and flash helpers

When `klyro-security` is configured, templates can use:

```html
<form method="post">
  <input type="hidden" name="_csrf_token" value="{{ csrf_token() }}">
  <input name="email" value="{{ old('email') }}">
  {% if errors('email') %}<p>{{ errors('email') }}</p>{% endif %}
</form>
```

`flash()` exposes session flash messages. `old()` and `errors()` read the values
stored by `klyro_view.Form` after a validation failure. See [forms.md](forms.md).

## Error pages

`ErrorPages` renders `errors/{status}.html` and falls back to
`errors/error.html`. The package supplies a generic fallback; applications can
override any status template:

- 400, 401, 403, 404, 405, 419, 422, 429, 500, 503

HTML rendering is used only when the request explicitly accepts `text/html`.
API/JSON requests keep JSON error bodies. Production 500 pages do not include
details; development mode includes the configured detail string.

```python
from klyro import HTTPException
from klyro_view import ErrorPages, ViewEngine

pages = ErrorPages(app.container.resolve(ViewEngine), debug=app.debug)
app.add_exception_handler(HTTPException, pages.handle_http)
app.add_exception_handler(Exception, pages.handle_exception)
```

## Caching and development

- Development: `auto_reload=True`, no compiled cache.
- Production: `auto_reload=False`, `cache_templates=True`, and a writable
  `cache_dir`.
- `klyro view:clear` removes compiled cache directories.

## Limitations

- Jinja2 is the only built-in template engine.
- No template compilation to standalone Python modules.
- No automatic component discovery or props system beyond Jinja includes.
- No custom JavaScript bundler; assets are fingerprinted locally or integrated
  with a Vite manifest.

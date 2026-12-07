# HTMX Integration

HTMX support lives in `klyro-view` and is optional. `klyro-core` does not depend
on HTMX request headers or response conventions.

## Detection

```python
from klyro_view import Htmx, is_htmx

if is_htmx(request):
    return views.render("partials/users.html", {"users": users}, request=request)
```

Or use request state:

```python
app.add_middleware(HtmxMiddleware())
assert request.state["htmx"] is True
```

## Partial and full rendering

```python
htmx = Htmx()


async def users(request: Request):
    users = await user_service.list()
    return htmx.render(
        request,
        views,
        template="pages/users.html",
        partial="partials/users.html",
        context={"users": users},
    )
```

A normal request renders the full page. An HTMX request renders the partial.

## Response headers

```python
response = views.render("pages/form.html", request=request)
htmx.redirect(response, "/users")
htmx.push_url(response, "/users?page=2")
htmx.retarget(response, "#content")
htmx.reswap(response, "outerHTML")
htmx.trigger(response, "user.saved", detail={"id": 1})
htmx.refresh(response)
```

Available helpers:

- `redirect()` → `HX-Redirect`
- `location()` → `HX-Location`
- `push_url()` / `replace_url()`
- `retarget()` / `reswap()` / `reselect()`
- `trigger()`
- `refresh()`

## Validation errors

```python
form = await Form.from_request(request, UserForm)
if not form.valid:
    return htmx.validation_errors(
        request,
        views,
        form,
        template="pages/users/new.html",
        partial="partials/user_form.html",
    )
```

The response uses status `422`, so HTMX swaps the validation fragment without a
full-page navigation.

## Security

- HTMX is still HTTP. Apply authentication, authorization, CSRF, and validation
  to partial endpoints exactly as to full pages.
- Do not render more data in a partial than the caller is allowed to see.
- Do not trust `HX-*` headers for authorization decisions.
- Use explicit CORS and CSRF configuration for cross-origin HTMX requests.

## Alpine.js

Alpine.js remains a browser-only dependency. Server helpers are provided by
`klyro_view.alpine`:

```python
from klyro_view import Alpine, AlpineConfig

alpine = Alpine(AlpineConfig(defer=True))
html = alpine.script_tag()
data = Alpine.data({"open": False, "name": "Ada"})
```

```html
<div x-data='{{ data }}' x-cloak>
  <button @click="open = !open">Toggle</button>
  <p x-show="open">Hello</p>
</div>
```

Klyro does not ship an Alpine component runtime or a JavaScript framework. Use
Alpine directly in templates and keep interaction state in the browser unless it
must be persisted through an API.

## Limitations

- No component auto-discovery for HTMX fragments.
- No built-in HTMX JavaScript bundle.
- Alpine helpers do not manage client-side state or component registration.

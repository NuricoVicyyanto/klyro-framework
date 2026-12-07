# Full-Stack Application

Server-rendered HTML with Jinja2 plus a JSON endpoint.

## Run

```bash
uv run uvicorn examples.full_stack.app:app --reload
```

Open <http://127.0.0.1:8000> and <http://127.0.0.1:8000/api>.

## Test

```bash
uv run pytest tests/integration/test_examples.py -q
```

## What it shows

- `ViewEngine` configured without a generated project.
- Template rendering with autoescaping.
- `HTMLResponse` and `JSONResponse` from the same application.
- Request injection into a view handler.

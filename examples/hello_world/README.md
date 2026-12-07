# Hello World

Smallest runnable Klyro application.

## Run

From the repository root:

```bash
uv run uvicorn examples.hello_world.app:app --reload
```

Open <http://127.0.0.1:8000> or <http://127.0.0.1:8000/hello/Ada>.

## Test

```bash
uv run pytest tests/integration/test_examples.py -q
```

## What it shows

- `Application` as an ASGI callable.
- Decorator routing.
- `TextResponse` and `JSONResponse`.
- Path parameter injection.

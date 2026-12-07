# REST API

Explicit API resources and OpenAPI 3.1 generation without automatic ORM field
exposure.

## Run

```bash
uv run uvicorn examples.rest_api.app:app --reload
```

```bash
curl http://127.0.0.1:8000/api/users
curl http://127.0.0.1:8000/api/users/1
curl http://127.0.0.1:8000/api/openapi.json
```

## Test

```bash
uv run pytest tests/integration/test_examples.py -q
```

## What it shows

- `Resource` with an explicit field list.
- `ResourceCollection` and metadata.
- Route metadata for OpenAPI.
- `OpenAPIGenerator` producing an OpenAPI 3.1 document.
- Safe 404 handling.

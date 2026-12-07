# Klyro Examples

Small, complete reference applications. Each example is runnable from the
repository root after `uv sync`.

| Example | Shows |
| --- | --- |
| [Hello World](hello_world/README.md) | Decorator routing and response types |
| [REST API](rest_api/README.md) | Resources, collections, OpenAPI |
| [Full Stack](full_stack/README.md) | Jinja2 views and JSON in one app |
| [Background Jobs](background_jobs/README.md) | Job dispatch and worker execution |

## Run an example

```bash
uv run uvicorn examples.hello_world.app:app --reload
```

## Test all examples

```bash
uv run pytest tests/integration/test_examples.py -q
```

Examples use documented public APIs and contain no production secrets. They are
reference applications, not deployment templates; see
[Deployment](../docs/deployment/index.md) for production topology.

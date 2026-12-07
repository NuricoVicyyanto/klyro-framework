# klyro-testing

In-process ASGI testing, database isolation, factories, diagnostics, and
development profiling for Klyro.

```python
from klyro_testing import TestClient

async with TestClient(app) as client:
    response = await client.get("/")
    response.assert_ok()
```

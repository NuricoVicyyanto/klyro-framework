# klyro-api

Safe API resource serialization, offset/cursor pagination, and OpenAPI 3.x
documentation for Klyro.

```python
from klyro_api import Resource


class UserResource(Resource):
    fields = ("id", "email", "name")
    type = "users"
```

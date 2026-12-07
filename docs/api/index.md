# API Resources, Pagination, and OpenAPI

`klyro-api` provides safe resource serialization, offset/cursor pagination, and
OpenAPI 3.1 documentation. It is independent of React or Vue.

```bash
pip install klyro-api
```

## API resources

Only declared fields are exposed:

```python
from klyro_api import Resource


class UserResource(Resource[User]):
    type = "users"
    fields = ("id", "email", "name", "created_at")
    computed = {"display_name": lambda user: user.name.title()}
```

```python
return UserResource(user).to_dict()
```

```json
{
  "type": "users",
  "id": 1,
  "email": "ada@example.com",
  "name": "Ada Lovelace",
  "display_name": "Ada Lovelace",
  "created_at": "2026-12-07T10:00:00+00:00"
}
```

Fields named `password`, `password_hash`, `token`, `secret`, `api_key`,
`private_key`, `credential`, or `authorization` are rejected. There is no
automatic ORM attribute dump.

### Nested resources

```python
class PostResource(Resource[Post]):
    type = "posts"
    fields = ("id", "title")
    relationships = {"author": UserResource}
```

Nested resources are serialized recursively using the same explicit-field rules.

### Conditional fields and collections

```python
class UserResource(Resource[User]):
    fields = ("id", "email", "phone")
    include_when = {"phone": lambda user: user.phone_visible}
```

```python
from klyro_api import ResourceCollection

return ResourceCollection(
    UserResource,
    users,
    meta={"total": len(users)},
    links={"self": "/api/users"},
).to_dict()
```

## Offset pagination

```python
from klyro_api import OffsetPaginator

paginator = OffsetPaginator(default_per_page=20, max_per_page=100)


async def index(request: Request):
    async with database.session() as session:
        page = await paginator.paginate(
            session.query(User).order_by(User.id),
            page=int(request.query_params.get("page", "1")),
            per_page=int(request.query_params.get("per_page", "20")),
            path="/api/users",
        )
    return page.to_dict(UserResource)
```

`OffsetPage` exposes `items`, `total`, `page`, `per_page`, `pages`, `meta`, and
`links` with `self`, `first`, `prev`, `next`, and `last`.

## Cursor pagination

```python
from klyro_api import CursorPaginator

paginator = CursorPaginator(
    User,
    secret=os.environ["API_CURSOR_SECRET"],
    order_field="id",
    direction="asc",
    default_per_page=20,
)


async def index(request: Request):
    async with database.session() as session:
        page = await paginator.paginate(
            session.query(User),
            cursor=request.query_params.get("cursor"),
            limit=int(request.query_params.get("limit", "20")),
            path="/api/users",
        )
    return page.to_dict(UserResource)
```

Cursors are HMAC-signed, deterministic keyset cursors. Invalid or tampered
cursors raise a `400 Invalid cursor` response. Ordering always includes the
configured order field and the primary key as a tie-breaker.

## OpenAPI

```python
from klyro_api import ApiDocs, OpenAPIConfig, OpenAPIGenerator

config = OpenAPIConfig(
    title="Example API",
    version="2026-12-07",
    bearer_auth=True,
    session_auth=True,
    include_prefixes=("/api",),
)
ApiDocs(app, config).mount()
```

This registers:

- `/api/openapi.json` — generated OpenAPI 3.1 document
- `/api/docs` — Swagger UI
- `/api/redoc` — ReDoc

Route metadata is supplied at registration:

```python
@app.post(
    "/api/users",
    name="users.create",
    metadata={
        "summary": "Create a user",
        "tags": ("users",),
        "request_model": UserInput,
        "response_model": UserOutput,
        "status_code": 201,
        "security": ("bearerAuth",),
    },
)
async def create_user(request: Request) -> dict[str, object]: ...
```

Pydantic models generate request/response schemas and nested `$defs` are merged
into `components.schemas`. Error schemas and validation responses are generated
automatically. Internal routes can be excluded with `metadata={"include": False}`
or `exclude_paths`.

### API versioning

Use a path prefix and version in the document info:

```python
config = OpenAPIConfig(
    title="Example API",
    version="2026-12-07",
    include_prefixes=("/api/v1",),
)
```

Register versioned routes under `/api/v1/...`. Separate `ApiDocs` instances can
document different prefixes.

### CLI

```bash
klyro api:docs --title "Example API" --version 1.0.0
klyro api:docs --output openapi.json
```

## React and Vue

React and Vue are not Klyro dependencies. A decoupled frontend can call the same
JSON API:

```javascript
const response = await fetch("/api/v1/users?per_page=20", {
  headers: { Authorization: `Bearer ${token}` },
});
const payload = await response.json();
```

Use CORS with explicit origins and credentials rules, bearer or session auth as
appropriate, JSON error bodies, and pagination metadata/links. Deploy the frontend
separately behind the same reverse proxy or a different origin with matching CORS.

## Limitations

- No GraphQL or JSON:API media type.
- No automatic resource generation from ORM models.
- No OpenAPI UI assets are bundled; Swagger UI/ReDoc use CDNs.
- Cursor pagination requires a stable, indexed order field and a signing secret.

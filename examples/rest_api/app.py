"""REST API example using explicit resources and OpenAPI generation."""

from __future__ import annotations

from dataclasses import dataclass

from klyro import Application, JSONResponse
from klyro_api import OpenAPIConfig, OpenAPIGenerator, Resource, ResourceCollection


@dataclass(frozen=True, slots=True)
class User:
    id: int
    email: str
    name: str


class UserResource(Resource[User]):
    type = "users"
    fields = ("id", "email", "name")


USERS = (
    User(1, "ada@example.com", "Ada Lovelace"),
    User(2, "grace@example.com", "Grace Hopper"),
)

app = Application()


@app.get(
    "/api/users",
    name="users.index",
    metadata={"summary": "List users", "tags": ("users",)},
)
async def list_users() -> JSONResponse:
    return JSONResponse(
        ResourceCollection(UserResource, USERS, meta={"total": len(USERS)}).to_dict()
    )


@app.get(
    "/api/users/{user_id:int}",
    name="users.show",
    metadata={"summary": "Show a user", "tags": ("users",)},
)
async def show_user(user_id: int) -> JSONResponse:
    user = next((item for item in USERS if item.id == user_id), None)
    if user is None:
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    return JSONResponse(UserResource(user).to_dict())


@app.get("/api/openapi.json", name="openapi")
async def openapi() -> JSONResponse:
    config = OpenAPIConfig(title="Klyro Example API", version="1.0.0", include_prefixes=("/api",))
    return JSONResponse(OpenAPIGenerator(app, config).document())

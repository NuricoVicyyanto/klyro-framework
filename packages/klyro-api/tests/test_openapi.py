from __future__ import annotations

from pydantic import BaseModel

from klyro import Application, Request
from klyro_api import ApiDocs, OpenAPIConfig, OpenAPIGenerator


class Address(BaseModel):
    city: str


class UserInput(BaseModel):
    email: str
    address: Address


class UserOutput(BaseModel):
    id: int
    email: str


def _app() -> Application:
    app = Application()

    @app.get(
        "/api/users/{user_id:int}",
        name="users.show",
        metadata={
            "summary": "Get a user",
            "tags": ("users",),
            "response_model": UserOutput,
            "auth": "bearer",
        },
    )
    async def show(user_id: int) -> dict[str, object]:
        return {"id": user_id}

    @app.get(
        "/api/users",
        name="users.index",
        metadata={
            "summary": "List users",
            "response_model": list[UserOutput],
        },
    )
    async def index() -> list[dict[str, object]]:
        return []

    @app.post(
        "/api/users",
        name="users.create",
        metadata={
            "summary": "Create a user",
            "request_model": UserInput,
            "response_model": UserOutput,
            "status_code": 201,
            "security": ("bearerAuth",),
        },
    )
    async def create() -> dict[str, object]:
        return {"id": 1}

    @app.get("/health", name="health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get(
        "/internal/secret",
        name="internal.secret",
        metadata={"include": False, "summary": "Internal"},
    )
    async def internal() -> dict[str, str]:
        return {"secret": "never document"}

    return app


def test_openapi_generation_paths_schemas_security_and_exclusions() -> None:
    app = _app()
    config = OpenAPIConfig(
        title="Example API",
        version="2026-12-07",
        bearer_auth=True,
        session_auth=True,
        include_prefixes=("/api",),
    )
    document = OpenAPIGenerator(app, config).document()

    assert document["openapi"] == "3.1.0"
    assert document["info"] == {"title": "Example API", "version": "2026-12-07"}
    assert "/api/users/{user_id}" in document["paths"]
    assert "/api/users" in document["paths"]
    assert "/health" not in document["paths"]
    assert "/internal/secret" not in document["paths"]
    operation = document["paths"]["/api/users/{user_id}"]["get"]
    assert operation["summary"] == "Get a user"
    assert operation["tags"] == ["users"]
    assert operation["security"] == [{"bearerAuth": []}]
    assert operation["parameters"][0]["schema"] == {"type": "integer"}
    assert "UserOutput" in document["components"]["schemas"]
    assert "Address" in document["components"]["schemas"]
    assert "UserInput" in document["components"]["schemas"]
    assert "Error" in document["components"]["schemas"]
    assert document["components"]["securitySchemes"]["bearerAuth"]["scheme"] == "bearer"
    assert document["components"]["securitySchemes"]["sessionAuth"]["in"] == "cookie"

    listing = document["paths"]["/api/users"]["get"]
    assert listing["responses"]["200"]["content"]["application/json"]["schema"]["type"] == "array"
    create = document["paths"]["/api/users"]["post"]
    assert create["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith(
        "/UserInput"
    )
    assert create["security"] == [{"bearerAuth": []}]
    assert "422" in create["responses"]


async def test_api_docs_mount_json_swagger_and_redoc() -> None:
    app = _app()
    docs = ApiDocs(
        app,
        OpenAPIConfig(
            title="Mounted API",
            docs_path="/api/docs",
            redoc_path="/api/redoc",
            openapi_path="/api/openapi.json",
        ),
    )
    docs.mount()

    openapi_response = await app.handle_request(Request(path="/api/openapi.json"))
    assert openapi_response.status_code == 200
    assert b'"openapi":"3.1.0"' in openapi_response.body

    swagger = await app.handle_request(Request(path="/api/docs"))
    assert swagger.status_code == 200
    assert b"swagger-ui" in swagger.body
    assert b"/api/openapi.json" in swagger.body

    redoc = await app.handle_request(Request(path="/api/redoc"))
    assert redoc.status_code == 200
    assert b"redoc" in redoc.body
    assert b"/api/openapi.json" in redoc.body


def test_openapi_config_validation() -> None:
    import pytest

    with pytest.raises(ValueError, match="start with"):
        OpenAPIConfig(docs_path="api/docs")
    with pytest.raises(Exception, match="Invalid OpenAPI configuration"):
        OpenAPIConfig.from_mapping({"openapi_path": 1})

from __future__ import annotations

import html
import re
from collections.abc import Mapping
from typing import Any, get_args, get_origin

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from klyro import Application, JSONResponse, Request, Response
from klyro_api.exceptions import OpenAPIError

__all__ = ["ApiDocs", "OpenAPIConfig", "OpenAPIGenerator", "ReDocUI", "SwaggerUI"]

_PARAMETER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)(?::([A-Za-z_]+))?\}")


class OpenAPIConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    title: str = "Klyro API"
    version: str = "1.0.0"
    description: str = ""
    servers: tuple[dict[str, Any], ...] = ()
    openapi_path: str = "/api/openapi.json"
    docs_path: str = "/api/docs"
    redoc_path: str = "/api/redoc"
    include_prefixes: tuple[str, ...] = ("/api",)
    exclude_paths: tuple[str, ...] = ()
    bearer_auth: bool = True
    session_auth: bool = False
    validation_error: bool = True
    common_errors: tuple[int, ...] = (400, 401, 403, 404, 500)

    @field_validator("openapi_path", "docs_path", "redoc_path")
    @classmethod
    def valid_path(cls, value: str) -> str:
        if not value.startswith("/"):
            raise ValueError("OpenAPI paths must start with '/'")
        return value

    @field_validator("include_prefixes", "exclude_paths")
    @classmethod
    def normalize_paths(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(dict.fromkeys(value.rstrip("/") or "/" for value in values))

    @classmethod
    def from_mapping(cls, values: Mapping[str, Any]) -> OpenAPIConfig:
        try:
            return cls.model_validate(dict(values))
        except ValidationError as exc:
            raise OpenAPIError(f"Invalid OpenAPI configuration: {exc}") from exc


def _model_schema(model: type[BaseModel]) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        raw = model.model_json_schema(
            ref_template="#/components/schemas/{model}",
        )
    except Exception as exc:
        raise OpenAPIError(f"Could not build schema for {model.__name__}: {exc}") from exc
    definitions = raw.pop("$defs", {})
    if not isinstance(definitions, dict):
        definitions = {}
    return raw, definitions


class OpenAPIGenerator:
    """Generate an OpenAPI 3.1 document from Klyro routes and Pydantic models."""

    def __init__(
        self,
        app: Application,
        config: OpenAPIConfig | None = None,
    ) -> None:
        self.app = app
        self.config = config or OpenAPIConfig()

    def document(self) -> dict[str, Any]:
        paths: dict[str, dict[str, Any]] = {}
        schemas: dict[str, Any] = {}
        for route in self.app.router.routes:
            metadata = dict(route.metadata or {})
            if metadata.get("openapi") is False:
                continue
            if not self._include(route.path, metadata):
                continue
            operation = self._operation(route, metadata, schemas)
            openapi_path = _PARAMETER.sub(lambda match: f"{{{match.group(1)}}}", route.path)
            paths.setdefault(openapi_path, {})[route.method.lower()] = operation

        if paths:
            self._error_schema(schemas)
        components: dict[str, Any] = {}
        if schemas:
            components["schemas"] = schemas
        security_schemes = self._security_schemes()
        if security_schemes:
            components["securitySchemes"] = security_schemes
        document: dict[str, Any] = {
            "openapi": "3.1.0",
            "info": {
                "title": self.config.title,
                "version": self.config.version,
            },
            "paths": paths,
        }
        if self.config.description:
            document["info"]["description"] = self.config.description
        if self.config.servers:
            document["servers"] = list(self.config.servers)
        if components:
            document["components"] = components
        return document

    def _include(self, path: str, metadata: Mapping[str, Any]) -> bool:
        if path in self.config.exclude_paths:
            return False
        explicit = metadata.get("include")
        if explicit is not None:
            return bool(explicit)
        return any(
            path == prefix or path.startswith(f"{prefix}/")
            for prefix in self.config.include_prefixes
        )

    def _operation(
        self,
        route: Any,
        metadata: Mapping[str, Any],
        schemas: dict[str, Any],
    ) -> dict[str, Any]:
        operation: dict[str, Any] = {
            "operationId": str(
                metadata.get("operation_id")
                or route.name
                or f"{route.method.lower()}_{route.path.strip('/').replace('/', '_')}"
            ),
            "responses": {},
        }
        summary = metadata.get("summary")
        if summary:
            operation["summary"] = str(summary)
        description = metadata.get("description")
        if description:
            operation["description"] = str(description)
        tags = metadata.get("tags")
        if tags:
            operation["tags"] = [str(tag) for tag in tags]
        if metadata.get("deprecated"):
            operation["deprecated"] = True
        parameters = self._path_parameters(route.path)
        if parameters:
            operation["parameters"] = parameters
        request_model = metadata.get("request_model")
        if isinstance(request_model, type) and issubclass(request_model, BaseModel):
            name = request_model.__name__
            model_schema, definitions = _model_schema(request_model)
            schemas.update(definitions)
            schemas[name] = model_schema
            operation["requestBody"] = {
                "required": bool(metadata.get("request_required", True)),
                "content": {
                    "application/json": {"schema": {"$ref": f"#/components/schemas/{name}"}}
                },
            }
        status = int(metadata.get("status_code", 200))
        response_model = metadata.get("response_model")
        response: dict[str, Any]
        if response_model is None:
            response = {
                "description": str(metadata.get("response_description", "Successful response"))
            }
            if status != 204:
                response["content"] = {"application/json": {"schema": {"type": "object"}}}
        elif isinstance(response_model, type) and issubclass(response_model, BaseModel):
            name = response_model.__name__
            model_schema, definitions = _model_schema(response_model)
            schemas.update(definitions)
            schemas[name] = model_schema
            response = {
                "description": str(metadata.get("response_description", "Successful response")),
                "content": {
                    "application/json": {"schema": {"$ref": f"#/components/schemas/{name}"}}
                },
            }
        else:
            if get_origin(response_model) in (list, tuple):
                args = get_args(response_model)
                if not args or not isinstance(args[0], type) or not issubclass(args[0], BaseModel):
                    raise OpenAPIError("response_model lists must contain a Pydantic model")
                name = args[0].__name__
                model_schema, definitions = _model_schema(args[0])
                schemas.update(definitions)
                schemas[name] = model_schema
                response = {
                    "description": str(metadata.get("response_description", "Successful response")),
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "array",
                                "items": {"$ref": f"#/components/schemas/{name}"},
                            }
                        }
                    },
                }
            else:
                raise OpenAPIError("response_model must be a Pydantic model or list of models")
        operation["responses"][str(status)] = response
        if self.config.validation_error and request_model is not None:
            operation["responses"].setdefault(
                "422",
                {
                    "description": "Validation error",
                    "content": {
                        "application/json": {"schema": {"$ref": "#/components/schemas/Error"}}
                    },
                },
            )
        for code in self.config.common_errors:
            if str(code) not in operation["responses"]:
                operation["responses"][str(code)] = {
                    "description": "Error response",
                    "content": {
                        "application/json": {"schema": {"$ref": "#/components/schemas/Error"}}
                    },
                }
        security = metadata.get("security")
        if security:
            operation["security"] = [{str(name): []} for name in security]
        elif self.config.bearer_auth and metadata.get("auth") == "bearer":
            operation["security"] = [{"bearerAuth": []}]
        elif self.config.session_auth and metadata.get("auth") == "session":
            operation["security"] = [{"sessionAuth": []}]
        return operation

    @staticmethod
    def _path_parameters(path: str) -> list[dict[str, Any]]:
        parameters: list[dict[str, Any]] = []
        for match in _PARAMETER.finditer(path):
            name = match.group(1)
            converter = match.group(2) or "str"
            schema: dict[str, Any] = (
                {"type": "integer"} if converter == "int" else {"type": "string"}
            )
            parameters.append(
                {
                    "name": name,
                    "in": "path",
                    "required": True,
                    "schema": schema,
                }
            )
        return parameters

    def _security_schemes(self) -> dict[str, Any]:
        schemes: dict[str, Any] = {}
        if self.config.bearer_auth:
            schemes["bearerAuth"] = {
                "type": "http",
                "scheme": "bearer",
                "bearerFormat": "Klyro API token",
            }
        if self.config.session_auth:
            schemes["sessionAuth"] = {
                "type": "apiKey",
                "in": "cookie",
                "name": "klyro_session",
            }
        return schemes

    def _error_schema(self, schemas: dict[str, Any]) -> None:
        schemas.setdefault(
            "Error",
            {
                "type": "object",
                "properties": {"detail": {"type": "string"}},
                "required": ["detail"],
            },
        )


class SwaggerUI:
    def __init__(self, spec_url: str, *, title: str = "API Docs") -> None:
        self.spec_url = spec_url
        self.title = title

    def html(self) -> str:
        title = html.escape(self.title)
        spec = html.escape(self.spec_url, quote=True)
        return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css">
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
  <script>
    window.ui = SwaggerUIBundle({{url: "{spec}", dom_id: "#swagger-ui"}});
  </script>
</body>
</html>"""


class ReDocUI:
    def __init__(self, spec_url: str, *, title: str = "API Docs") -> None:
        self.spec_url = spec_url
        self.title = title

    def html(self) -> str:
        title = html.escape(self.title)
        spec = html.escape(self.spec_url, quote=True)
        return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
</head>
<body>
  <redoc spec-url="{spec}"></redoc>
  <script src="https://cdn.jsdelivr.net/npm/redoc@next/bundles/redoc.standalone.js"></script>
</body>
</html>"""


class ApiDocs:
    """Mount OpenAPI JSON, Swagger UI, and ReDoc routes on a Klyro app."""

    def __init__(
        self,
        app: Application,
        config: OpenAPIConfig | None = None,
    ) -> None:
        self.app = app
        self.config = config or OpenAPIConfig()
        self.generator = OpenAPIGenerator(app, self.config)

    def mount(self) -> None:
        config = self.config

        async def openapi(_: Request) -> JSONResponse:
            return JSONResponse(self.generator.document())

        async def swagger(_: Request) -> Response:
            return Response(
                SwaggerUI(config.openapi_path, title=config.title).html(),
                media_type="text/html; charset=utf-8",
            )

        async def redoc(_: Request) -> Response:
            return Response(
                ReDocUI(config.openapi_path, title=config.title).html(),
                media_type="text/html; charset=utf-8",
            )

        self.app.get(
            config.openapi_path,
            openapi,
            name="api.openapi",
            metadata={"openapi": False},
        )
        self.app.get(
            config.docs_path,
            swagger,
            name="api.docs",
            metadata={"openapi": False},
        )
        self.app.get(
            config.redoc_path,
            redoc,
            name="api.redoc",
            metadata={"openapi": False},
        )

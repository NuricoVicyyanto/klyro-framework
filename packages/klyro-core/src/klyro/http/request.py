from __future__ import annotations

import json
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any, TypeVar
from urllib.parse import parse_qs

from pydantic import BaseModel, ValidationError

from klyro.asgi import Receive
from klyro.exceptions import HTTPException
from klyro.http.headers import Headers
from klyro.http.query import QueryParams

__all__ = ["Request"]

_ModelT = TypeVar("_ModelT", bound=BaseModel)


async def _read_body(receive: Receive, max_body_size: int | None = None) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        message = await receive()
        message_type = message.get("type")
        if message_type == "http.request":
            chunk = message.get("body", b"")
            if not isinstance(chunk, bytes):
                raise TypeError("ASGI http.request body must be bytes")
            total += len(chunk)
            if max_body_size is not None and total > max_body_size:
                raise HTTPException(413, "Request body is too large")
            chunks.append(chunk)
            if not message.get("more_body", False):
                break
        elif message_type == "http.disconnect":
            break
        else:
            raise RuntimeError(
                f"Unexpected ASGI message during request body read: {message_type!r}"
            )
    return b"".join(chunks)


class Request:
    """An immutable view of an HTTP request except for per-request ``state``.

    Instances are normally created by the application through
    :meth:`Request.from_scope`. The constructor is public for testing and
    embedding scenarios.
    """

    __slots__ = (
        "_body",
        "_client",
        "_headers",
        "_http_version",
        "_method",
        "_path",
        "_path_params",
        "_query_params",
        "_scheme",
        "state",
    )

    def __init__(
        self,
        *,
        method: str = "GET",
        path: str = "/",
        query_string: str = "",
        headers: Mapping[str, str] | Headers | None = None,
        body: bytes = b"",
        path_params: Mapping[str, str | int] | None = None,
        client: tuple[str, int] | None = None,
        scheme: str = "http",
        http_version: str = "1.1",
        state: dict[str, Any] | None = None,
    ) -> None:
        self._method = method.upper()
        self._path = path
        self._query_params = QueryParams(query_string)
        self._headers = Headers(headers)
        self._body = body
        self._path_params = MappingProxyType(dict(path_params or {}))
        self._client = client
        self._scheme = scheme
        self._http_version = http_version
        self.state: dict[str, Any] = {} if state is None else state

    @classmethod
    async def from_scope(
        cls,
        scope: Mapping[str, Any],
        receive: Receive,
        *,
        path_params: Mapping[str, str | int] | None = None,
        max_body_size: int | None = None,
    ) -> Request:
        """Build a request from an ASGI HTTP scope and consume its body."""
        raw_headers = scope.get("headers", [])
        headers = Headers(
            (name.decode("latin-1"), value.decode("latin-1")) for name, value in raw_headers
        )
        raw_query = scope.get("query_string", b"")
        if isinstance(raw_query, bytes):
            query_string = raw_query.decode("latin-1")
        else:
            query_string = str(raw_query)
        client = scope.get("client")
        resolved_client: tuple[str, int] | None = None
        if (
            isinstance(client, tuple)
            and len(client) == 2
            and isinstance(client[0], str)
            and isinstance(client[1], int)
        ):
            resolved_client = (client[0], client[1])
        path = scope.get("path", "/")
        method = scope.get("method", "GET")
        scheme = scope.get("scheme", "http")
        http_version = scope.get("http_version", "1.1")
        return cls(
            method=method if isinstance(method, str) else "GET",
            path=path if isinstance(path, str) else "/",
            query_string=query_string,
            headers=headers,
            body=await _read_body(receive, max_body_size),
            path_params=path_params,
            client=resolved_client,
            scheme=scheme if isinstance(scheme, str) else "http",
            http_version=http_version if isinstance(http_version, str) else "1.1",
        )

    @property
    def method(self) -> str:
        """The uppercase HTTP method."""
        return self._method

    @property
    def path(self) -> str:
        """The request path, excluding the query string."""
        return self._path

    @property
    def query_params(self) -> QueryParams:
        """Parsed query parameters."""
        return self._query_params

    @property
    def headers(self) -> Headers:
        """Case-insensitive request headers."""
        return self._headers

    @property
    def body(self) -> bytes:
        """The complete request body."""
        return self._body

    @property
    def path_params(self) -> Mapping[str, str | int]:
        """Path parameters extracted by the router."""
        return self._path_params

    @property
    def client(self) -> tuple[str, int] | None:
        """The client address, when provided by the ASGI server."""
        return self._client

    @property
    def scheme(self) -> str:
        """The URL scheme (``http`` or ``https``)."""
        return self._scheme

    @property
    def http_version(self) -> str:
        """The HTTP protocol version reported by the ASGI server."""
        return self._http_version

    def _set_path_params(self, params: Mapping[str, str | int]) -> None:
        self._path_params = MappingProxyType(dict(params))

    def text(self) -> str:
        """Decode the body as UTF-8, replacing invalid byte sequences."""
        return self._body.decode("utf-8", errors="replace")

    def json(self) -> Any:
        """Parse the body as JSON.

        Raises:
            HTTPException: 400 when the body is empty or invalid JSON.
        """
        if not self._body:
            raise HTTPException(400, "Request body is empty")
        try:
            return json.loads(self._body)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise HTTPException(400, "Invalid JSON body") from exc

    def form(self) -> dict[str, str | list[str]]:
        """Parse an ``application/x-www-form-urlencoded`` body.

        Repeated fields become lists; single fields become strings. Other
        content types return an empty mapping. Multipart parsing is not
        implemented.
        """
        content_type = self.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/x-www-form-urlencoded":
            return {}
        parsed = parse_qs(self.text(), keep_blank_values=True)
        return {key: values[0] if len(values) == 1 else values for key, values in parsed.items()}

    def validate(self, model: type[_ModelT]) -> _ModelT:
        """Validate the JSON body against a Pydantic model.

        Raises:
            HTTPException: 400 for invalid JSON and 422 for schema violations.
        """
        payload = self.json()
        try:
            return model.model_validate(payload)
        except ValidationError as exc:
            errors = [
                {
                    "type": error["type"],
                    "loc": list(error["loc"]),
                    "msg": error["msg"],
                    "input": error.get("input"),
                }
                for error in exc.errors(include_url=False)
            ]
            raise HTTPException(422, errors) from exc

    def __repr__(self) -> str:
        return f"Request(method={self._method!r}, path={self._path!r})"

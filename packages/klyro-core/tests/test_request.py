from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest
from pydantic import BaseModel, Field

from klyro import HTTPException, Request
from klyro.asgi import Receive


class UserPayload(BaseModel):
    name: str = Field(min_length=2)
    age: int = Field(ge=0)


async def make_request(
    *,
    method: str = "GET",
    path: str = "/users/7",
    query_string: str = "",
    headers: Mapping[str, str] | None = None,
    body: bytes = b"",
    path_params: Mapping[str, str | int] | None = None,
    client: tuple[str, int] | None = ("127.0.0.1", 5000),
) -> Request:
    messages: list[dict[str, Any]] = [{"type": "http.request", "body": body, "more_body": False}]

    async def receive() -> dict[str, Any]:
        return messages.pop(0)

    raw_headers = [
        (name.encode("latin-1"), value.encode("latin-1")) for name, value in (headers or {}).items()
    ]
    scope: dict[str, Any] = {
        "type": "http",
        "method": method,
        "path": path,
        "query_string": query_string.encode("latin-1"),
        "headers": raw_headers,
        "client": client,
        "scheme": "https",
        "http_version": "2",
    }
    return await Request.from_scope(scope, receive, path_params=path_params)


async def test_request_scope_parsing() -> None:
    request = await make_request(
        method="post",
        path="/users/7",
        query_string="tag=a&tag=b",
        headers={"Content-Type": "application/json", "X-Test": "one"},
        body=b'{"name":"Ada","age":36}',
        path_params={"user_id": 7},
    )

    assert request.method == "POST"
    assert request.path == "/users/7"
    assert request.query_params.get_all("tag") == ["a", "b"]
    assert request.headers["content-type"] == "application/json"
    assert request.client == ("127.0.0.1", 5000)
    assert request.scheme == "https"
    assert request.http_version == "2"
    assert request.path_params == {"user_id": 7}
    assert request.body == b'{"name":"Ada","age":36}'
    assert request.text() == '{"name":"Ada","age":36}'
    assert request.json() == {"name": "Ada", "age": 36}


async def test_request_state_is_per_request() -> None:
    first = await make_request()
    second = await make_request()

    first.state["request_id"] = "abc"

    assert second.state == {}
    assert first.state == {"request_id": "abc"}


async def test_path_params_are_read_only() -> None:
    request = await make_request(path_params={"user_id": 7})

    with pytest.raises(TypeError):
        request.path_params["user_id"] = 8  # type: ignore[index]


async def test_request_validation_success_and_failure() -> None:
    valid = await make_request(body=b'{"name":"Ada","age":36}')
    invalid = await make_request(body=b'{"name":"A","age":-1}')

    payload = valid.validate(UserPayload)
    assert payload.name == "Ada"
    assert payload.age == 36

    with pytest.raises(HTTPException) as raised:
        invalid.validate(UserPayload)
    assert raised.value.status_code == 422
    assert isinstance(raised.value.detail, list)
    locations = {tuple(error["loc"]) for error in raised.value.detail}
    assert ("name",) in locations
    assert ("age",) in locations


async def test_invalid_and_empty_json_are_bad_requests() -> None:
    empty = await make_request()
    malformed = await make_request(body=b"{not-json")

    with pytest.raises(HTTPException, match="empty") as empty_error:
        empty.json()
    assert empty_error.value.status_code == 400

    with pytest.raises(HTTPException, match="Invalid JSON") as malformed_error:
        malformed.json()
    assert malformed_error.value.status_code == 400


async def test_text_replaces_invalid_utf8() -> None:
    request = await make_request(body=b"\xffhello")

    assert request.text() == "\ufffdhello"


async def test_request_body_can_disconnect() -> None:
    messages = [{"type": "http.disconnect"}]

    async def receive() -> dict[str, Any]:
        return messages.pop(0)

    request = await Request.from_scope(
        {"type": "http", "method": "GET", "path": "/", "headers": []},
        receive,
    )

    assert request.body == b""


async def test_unexpected_asgi_message_is_rejected() -> None:
    async def receive() -> dict[str, Any]:
        return {"type": "unexpected"}

    with pytest.raises(RuntimeError, match="Unexpected ASGI message"):
        await Request.from_scope(
            {"type": "http", "method": "GET", "path": "/", "headers": []},
            receive,
        )


async def test_from_scope_accepts_a_receive_callable_type() -> None:
    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    receive_callable: Receive = receive
    request = await Request.from_scope(
        {"type": "http", "method": "GET", "path": "/", "headers": []},
        receive_callable,
    )

    assert request.method == "GET"

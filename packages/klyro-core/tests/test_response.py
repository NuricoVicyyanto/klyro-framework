from __future__ import annotations

import pytest

from klyro import HTTPStatus, JSONResponse, Response, TextResponse


def test_generic_response_encodes_text_and_preserves_headers() -> None:
    response = Response("hello", status_code=HTTPStatus.CREATED, headers={"X-Test": "one"})

    assert response.status_code == 201
    assert response.body == b"hello"
    assert response.headers["X-Test"] == "one"
    assert "content-type" not in response.headers


def test_generic_response_media_type_does_not_override_explicit_header() -> None:
    auto = Response("hello", media_type="text/plain; charset=utf-8")
    explicit = Response(
        "hello",
        media_type="text/plain",
        headers={"Content-Type": "text/custom"},
    )

    assert auto.headers["content-type"] == "text/plain; charset=utf-8"
    assert explicit.headers["content-type"] == "text/custom"


def test_response_rejects_invalid_status_and_content() -> None:
    with pytest.raises(ValueError, match="between 100 and 599"):
        Response(status_code=99)
    with pytest.raises(TypeError, match="bytes or str"):
        Response(123)  # type: ignore[arg-type]


def test_json_response_is_compact_utf8_and_typed() -> None:
    response = JSONResponse({"message": "Héllo", "ok": True})

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.body == '{"message":"Héllo","ok":true}'.encode()


def test_json_response_rejects_non_serializable_content() -> None:
    with pytest.raises(TypeError, match="not JSON serializable"):
        JSONResponse({"value": object()})


def test_text_response_sets_media_type() -> None:
    response = TextResponse("plain", status_code=202)

    assert response.status_code == 202
    assert response.headers["content-type"] == "text/plain; charset=utf-8"
    assert response.body == b"plain"

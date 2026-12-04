from __future__ import annotations

import pytest

from klyro import Headers


def test_headers_are_case_insensitive_and_preserve_order() -> None:
    headers = Headers([("Content-Type", "application/json"), ("X-Test", "one")])

    assert headers["content-type"] == "application/json"
    assert headers.get("CONTENT-TYPE") == "application/json"
    assert headers.get("missing", "fallback") == "fallback"
    assert list(headers) == ["Content-Type", "X-Test"]
    assert headers.to_list() == [("Content-Type", "application/json"), ("X-Test", "one")]


def test_duplicate_headers_are_joined_and_available_individually() -> None:
    headers = Headers([("Accept", "text/plain"), ("accept", "application/json")])

    assert headers["Accept"] == "text/plain, application/json"
    assert headers.get_all("ACCEPT") == ["text/plain", "application/json"]
    assert len(headers) == 1


def test_set_and_remove_operate_on_all_casing_variants() -> None:
    headers = Headers([("Set-Cookie", "a=1"), ("set-cookie", "b=2")])

    headers.set("SET-COOKIE", "c=3")
    assert headers.get_all("set-cookie") == ["c=3"]

    headers.remove("Set-Cookie")
    assert "set-cookie" not in headers
    headers.remove("missing")


def test_headers_copy_is_independent() -> None:
    original = Headers({"X-Test": "one"})
    copied = original.copy()
    copied.set("X-Test", "two")

    assert original["X-Test"] == "one"
    assert copied["X-Test"] == "two"


def test_headers_asgi_encoding_and_validation() -> None:
    headers = Headers({"X-Test": "value"})

    assert headers.to_asgi() == [(b"X-Test", b"value")]

    with pytest.raises(ValueError, match="Invalid HTTP header name"):
        Headers({"Bad Header": "value"})
    with pytest.raises(ValueError, match="newline"):
        Headers({"X-Test": "line\r\nInjected: yes"})


def test_headers_reject_non_string_values() -> None:
    with pytest.raises(TypeError, match="must be a string"):
        Headers({"X-Test": 1})  # type: ignore[dict-item]

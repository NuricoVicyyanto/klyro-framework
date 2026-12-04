from __future__ import annotations

from klyro import QueryParams


def test_query_params_parse_values_and_blanks() -> None:
    params = QueryParams("page=2&tag=a&tag=b&empty=&encoded=hello+world")

    assert params["page"] == "2"
    assert params["empty"] == ""
    assert params["encoded"] == "hello world"
    assert params.get_all("tag") == ["a", "b"]
    assert "tag" in params
    assert "missing" not in params
    assert list(params) == ["page", "tag", "empty", "encoded"]
    assert len(params) == 4
    assert params.to_dict() == {
        "page": "2",
        "tag": "b",
        "empty": "",
        "encoded": "hello world",
    }


def test_query_params_missing_key_raises() -> None:
    params = QueryParams()

    assert params.get("missing") is None
    assert len(params) == 0
    try:
        params["missing"]
    except KeyError:
        pass
    else:  # pragma: no cover - explicit failure path
        raise AssertionError("Expected KeyError")

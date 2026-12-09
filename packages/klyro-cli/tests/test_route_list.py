from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from klyro_cli.main import cli

runner = CliRunner()


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(cli, ["new", "demo"])
    assert result.exit_code == 0, result.output
    project = tmp_path / "demo"
    monkeypatch.chdir(project)
    return project


def test_route_list_prints_registered_routes(project: Path) -> None:
    result = runner.invoke(cli, ["route:list"])

    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines[0].startswith("METHOD")
    assert "GET" in result.output
    assert "/" in result.output
    assert "POST" in result.output
    assert "/echo" in result.output
    assert "app.controllers.home_controller.HomeController" in result.output


def test_route_list_supports_custom_app_path(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (project / "custom_app.py").write_text(
        """
from klyro import Application

app = Application()


@app.get("/custom")
async def custom() -> dict[str, bool]:
    return {"ok": True}
""".lstrip(),
        encoding="utf-8",
    )

    result = runner.invoke(cli, ["route:list", "--app", "custom_app:app"])

    assert result.exit_code == 0, result.output
    assert "GET" in result.output
    assert "/custom" in result.output
    assert "custom_app.custom" in result.output


def test_route_list_reports_empty_router(
    project: Path,
) -> None:
    (project / "empty_app.py").write_text(
        "from klyro import Application\n\napp = Application()\n",
        encoding="utf-8",
    )

    result = runner.invoke(cli, ["route:list", "--app", "empty_app:app"])

    assert result.exit_code == 0, result.output
    assert "No routes registered" in result.output


def test_route_list_reports_load_errors(project: Path) -> None:
    result = runner.invoke(cli, ["route:list", "--app", "missing_module:app"])

    assert result.exit_code != 0
    assert "Could not import module" in result.output


def test_route_list_json_output(project: Path) -> None:
    import json

    result = runner.invoke(cli, ["route:list", "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["count"] == len(payload["routes"])
    assert payload["app"] == "bootstrap.app:app"
    assert payload["routes"]
    first = payload["routes"][0]
    assert {"method", "path", "name", "handler"} <= set(first)
    assert any(route["path"] == "/health" for route in payload["routes"])


def test_route_list_json_empty_router(project: Path) -> None:
    import json

    (project / "empty_app.py").write_text(
        "from klyro import Application\n\napp = Application()\n",
        encoding="utf-8",
    )

    result = runner.invoke(cli, ["route:list", "--app", "empty_app:app", "--json"])

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["count"] == 0
    assert payload["routes"] == []

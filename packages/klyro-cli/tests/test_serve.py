from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from klyro_cli.commands import serve as serve_module
from klyro_cli.main import cli

runner = CliRunner()


class FakeUvicorn:
    def __init__(self) -> None:
        self.calls: list[tuple[Any, dict[str, Any]]] = []

    def run(self, app: Any, **kwargs: Any) -> None:
        self.calls.append((app, kwargs))


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(cli, ["new", "demo"])
    assert result.exit_code == 0, result.output
    project = tmp_path / "demo"
    monkeypatch.chdir(project)
    return project


@pytest.fixture
def fake_uvicorn(monkeypatch: pytest.MonkeyPatch) -> FakeUvicorn:
    fake = FakeUvicorn()
    monkeypatch.setattr(serve_module.uvicorn, "run", fake.run)
    return fake


def test_serve_uses_application_config_defaults(
    project: Path,
    fake_uvicorn: FakeUvicorn,
) -> None:
    result = runner.invoke(cli, ["serve"])

    assert result.exit_code == 0, result.output
    assert len(fake_uvicorn.calls) == 1
    app_path, kwargs = fake_uvicorn.calls[0]
    assert app_path == "bootstrap.app:app"
    assert kwargs == {
        "host": "127.0.0.1",
        "port": 8000,
        "reload": False,
        "app_dir": str(project),
    }
    assert "http://127.0.0.1:8000" in result.output


def test_serve_cli_options_override_config(
    project: Path,
    fake_uvicorn: FakeUvicorn,
) -> None:
    result = runner.invoke(
        cli,
        ["serve", "--host", "0.0.0.0", "--port", "9000", "--reload"],
    )

    assert result.exit_code == 0, result.output
    _, kwargs = fake_uvicorn.calls[0]
    assert kwargs["host"] == "0.0.0.0"
    assert kwargs["port"] == 9000
    assert kwargs["reload"] is True
    assert "Auto-reload enabled" in result.output


def test_serve_loads_env_file(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (project / ".env").write_text(
        "APP_HOST=0.0.0.0\nAPP_PORT=9100\n",
        encoding="utf-8",
    )
    fake = FakeUvicorn()
    monkeypatch.setattr(serve_module.uvicorn, "run", fake.run)

    result = runner.invoke(cli, ["serve"])

    assert result.exit_code == 0, result.output
    _, kwargs = fake.calls[0]
    assert kwargs["host"] == "0.0.0.0"
    assert kwargs["port"] == 9100


def test_serve_invalid_app_path_has_clear_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(cli, ["serve"])

    assert result.exit_code != 0
    assert "Could not import module" in result.output


def test_serve_invalid_import_string(project: Path, fake_uvicorn: FakeUvicorn) -> None:
    result = runner.invoke(cli, ["serve", "--app", "not-an-import"])

    assert result.exit_code != 0
    assert 'expected "module:attribute"' in result.output


def test_serve_rejects_invalid_port_range(project: Path, fake_uvicorn: FakeUvicorn) -> None:
    result = runner.invoke(cli, ["serve", "--port", "70000"])

    assert result.exit_code == 2
    assert "Invalid value" in result.output
    assert fake_uvicorn.calls == []


def test_serve_reports_invalid_server_configuration(
    project: Path,
    fake_uvicorn: FakeUvicorn,
) -> None:
    config_file = project / "config" / "server.py"
    config_file.write_text(
        config_file.read_text(encoding="utf-8").replace('"8000"', '"not-a-port"'),
        encoding="utf-8",
    )

    result = runner.invoke(cli, ["serve"])

    assert result.exit_code != 0
    assert "Invalid server configuration" in result.output
    assert fake_uvicorn.calls == []

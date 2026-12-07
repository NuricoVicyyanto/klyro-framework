from __future__ import annotations

import platform
from pathlib import Path

import pytest
from click.testing import CliRunner

from klyro import __version__
from klyro_cli.main import cli
from klyro_cli.project import create_project

runner = CliRunner()


def test_version_option() -> None:
    result = runner.invoke(cli, ["--version"])

    assert result.exit_code == 0
    assert result.output == f"Klyro {__version__}\n"


def test_help_lists_commands() -> None:
    result = runner.invoke(cli, ["--help"])

    assert result.exit_code == 0
    for command in ("new", "serve", "route:list", "about"):
        assert command in result.output


def test_about_command() -> None:
    result = runner.invoke(cli, ["about"])

    assert result.exit_code == 0
    assert f"Klyro {__version__}" in result.output
    assert f"Python {platform.python_version()}" in result.output
    assert platform.system() in result.output


def test_new_creates_complete_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(cli, ["new", "hello-world"])

    assert result.exit_code == 0, result.output
    project = tmp_path / "hello-world"
    assert project.is_dir()
    for relative in (
        "app/__init__.py",
        "app/controllers/home_controller.py",
        "app/controllers/api/__init__.py",
        "app/resources/__init__.py",
        "app/policies/__init__.py",
        "app/exceptions/__init__.py",
        "app/models/__init__.py",
        "app/providers/app_service_provider.py",
        "app/schedules.py",
        "app/services/greeting.py",
        "bootstrap/app.py",
        "config/app.py",
        "config/server.py",
        "config/database.py",
        "config/cache.py",
        "config/logging.py",
        "config/observability.py",
        "config/queue.py",
        "config/scheduler.py",
        "config/storage.py",
        "config/view.py",
        "config/assets.py",
        "config/vite.py",
        "database/.gitkeep",
        "database/seeders/__init__.py",
        "resources/views/layouts/app.html",
        "resources/views/pages/home.html",
        "resources/views/components/badge.html",
        "resources/views/errors/404.html",
        "resources/views/errors/500.html",
        "resources/assets/css/app.css",
        "resources/assets/js/app.js",
        "resources/assets/images/klyro-logo.svg",
        "public/.gitkeep",
        "routes/web.py",
        "storage/.gitkeep",
        "tests/test_app.py",
        "tests/test_configuration.py",
        "pyproject.toml",
        ".env.example",
        "README.md",
        ".gitignore",
    ):
        assert (project / relative).is_file(), relative

    all_text = "\n".join(
        path.read_text(encoding="utf-8") for path in project.rglob("*") if path.is_file()
    )
    assert "__PROJECT_NAME__" not in all_text
    assert "__KLYRO_SOURCES__" not in all_text
    pyproject = (project / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "hello-world"' in pyproject
    assert "klyro-database>=0.8.0" in pyproject
    assert "klyro-view>=0.8.0" in pyproject
    assert "klyro-api>=0.8.0" in pyproject
    assert "klyro-vite>=0.8.0" in pyproject
    assert "APP_NAME=hello-world" in (project / ".env.example").read_text(encoding="utf-8")
    assert "Created Klyro application" in result.output
    assert "uv run klyro serve" in result.output


def test_new_uses_explicit_destination_and_generates_valid_sources(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    destination = tmp_path / "custom" / "app-dir"

    result = runner.invoke(cli, ["new", "my-app", "--path", str(destination)])

    assert result.exit_code == 0, result.output
    assert destination.is_dir()

    import tomllib

    data = tomllib.loads((destination / "pyproject.toml").read_text(encoding="utf-8"))
    sources = data.get("tool", {}).get("uv", {}).get("sources", {})
    for entry in sources.values():
        assert Path(entry["path"]).is_dir()


def test_new_refuses_non_empty_destination(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    target = tmp_path / "existing"
    target.mkdir()
    (target / "keep.txt").write_text("keep", encoding="utf-8")

    result = runner.invoke(cli, ["new", "existing"])

    assert result.exit_code != 0
    assert "not empty" in result.output
    assert (target / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_new_rejects_invalid_names(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    for name in ("1invalid", "bad name", "bad/name", "bad.name"):
        result = runner.invoke(cli, ["new", name])
        assert result.exit_code != 0
        assert "Project names" in result.output


def test_create_project_accepts_empty_destination(tmp_path: Path) -> None:
    target = tmp_path / "empty"
    target.mkdir()

    created = create_project("empty", cwd=tmp_path)

    assert created == target.resolve()
    assert (target / "bootstrap" / "app.py").is_file()


def test_create_project_rejects_file_destination(tmp_path: Path) -> None:
    target = tmp_path / "file"
    target.write_text("not a directory", encoding="utf-8")

    from klyro_cli.project import ProjectGenerationError

    with pytest.raises(ProjectGenerationError, match="not a directory"):
        create_project("file", cwd=tmp_path)

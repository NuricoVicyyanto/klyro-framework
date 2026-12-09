from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from klyro_cli.main import cli

runner = CliRunner()


class _Result:
    returncode = 0


def _project(tmp_path: Path) -> Path:
    (tmp_path / "bootstrap").mkdir()
    (tmp_path / "app").mkdir()
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "1.0.0"\n'
        'dependencies = ["klyro-core>=1.0.0,<2.0.0"]\n'
        "[dependency-groups]\n"
        'dev = ["pytest>=8"]\n',
        encoding="utf-8",
    )
    (tmp_path / "bootstrap" / "app.py").write_text("app = None\n", encoding="utf-8")
    return tmp_path


def test_install_requires_a_klyro_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(cli, ["install"])

    assert result.exit_code != 0
    assert "Not inside a Klyro application" in result.output


def test_install_runs_uv_sync_with_options(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = _project(tmp_path)
    monkeypatch.chdir(project)
    monkeypatch.setattr("klyro_cli.commands.install.shutil.which", lambda name: "uv")
    calls: list[list[str]] = []

    def fake_run(command: list[str], *, cwd: Path, check: bool) -> _Result:
        calls.append(command)
        assert cwd == project.resolve()
        assert check is False
        return _Result()

    monkeypatch.setattr("klyro_cli.commands.install.subprocess.run", fake_run)

    result = runner.invoke(cli, ["install", "--no-dev", "--frozen"])

    assert result.exit_code == 0, result.output
    assert calls == [["uv", "sync", "--no-dev", "--frozen"]]
    assert "Dependencies installed." in result.output


def test_install_falls_back_to_pip_and_reports_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = _project(tmp_path)
    monkeypatch.chdir(project)
    monkeypatch.setattr("klyro_cli.commands.install.shutil.which", lambda name: None)
    calls: list[list[str]] = []

    class Failed(_Result):
        returncode = 7

    def fake_run(command: list[str], *, cwd: Path, check: bool) -> Failed:
        calls.append(command)
        return Failed()

    monkeypatch.setattr("klyro_cli.commands.install.subprocess.run", fake_run)

    result = runner.invoke(cli, ["install"])

    assert result.exit_code != 0
    assert calls
    assert calls[0][1:4] == ["-m", "pip", "install"]
    assert "klyro-core>=1.0.0,<2.0.0" in calls[0]
    assert "pytest>=8" in calls[0]
    assert "exit code 7" in result.output


def test_install_dry_run_does_not_execute(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = _project(tmp_path)
    monkeypatch.chdir(project)
    monkeypatch.setattr("klyro_cli.commands.install.shutil.which", lambda name: "uv")
    monkeypatch.setattr(
        "klyro_cli.commands.install.subprocess.run",
        lambda *args, **kwargs: pytest.fail("subprocess.run must not execute"),
    )

    result = runner.invoke(cli, ["install", "--dry-run"])

    assert result.exit_code == 0, result.output
    assert "Command: uv sync" in result.output

from __future__ import annotations

from pathlib import Path

import pytest

from klyro_cli.project import create_project
from klyro_cli.testing import invoke_cli


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    create_project("demo", cwd=tmp_path)
    monkeypatch.chdir(tmp_path / "demo")
    return tmp_path / "demo"


def test_config_check_and_redacted_debug_output(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+asyncpg://user:supersecret@localhost/app",
    )
    checked = invoke_cli(["config:check"], cwd=project)
    debug = invoke_cli(["debug:config"], cwd=project)

    assert checked.exit_code == 0, checked.output
    assert "Configuration OK" in checked.output
    assert debug.exit_code == 0, debug.output
    assert "supersecret" not in debug.output
    assert "***REDACTED***" in debug.output


def test_debug_routes_and_db_check(project: Path) -> None:
    routes = invoke_cli(["debug:routes"], cwd=project)
    database = invoke_cli(["db:check"], cwd=project)

    assert routes.exit_code == 0, routes.output
    assert "/api" in routes.output
    assert "home_controller" in routes.output
    assert database.exit_code == 0, database.output
    assert "ok default (sqlite)" in database.output


def test_doctor_and_test_commands(project: Path) -> None:
    doctor = invoke_cli(["doctor"], cwd=project)
    tested = invoke_cli(["test", "--", "-q"], cwd=project)

    assert doctor.exit_code == 0, doctor.output
    assert "[OK] Python" in doctor.output
    assert "[OK] Klyro" in doctor.output
    assert tested.exit_code == 0, tested.output
    assert "passed" in tested.output


def test_benchmark_command_outputs_machine_readable_report(project: Path) -> None:
    result = invoke_cli(["benchmark", "--iterations", "3", "--json"], cwd=project)

    assert result.exit_code == 0, result.output
    assert '"results"' in result.output
    assert '"router.static"' in result.output
    assert '"http.static"' in result.output


def test_strict_config_and_production_doctor_fail_safely(project: Path) -> None:
    strict = invoke_cli(["config:check", "--strict"], cwd=project)
    production = invoke_cli(["doctor", "--production"], cwd=project)

    assert strict.exit_code == 1
    assert "Production environment" in strict.output
    assert "Application key" in strict.output
    assert production.exit_code == 1
    assert "[FAIL] Production environment" in production.output


def test_doctor_json_output(project: Path) -> None:
    import json

    result = invoke_cli(["doctor", "--json"], cwd=project)

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["exit_code"] == 0
    assert payload["checks"]
    assert {"name", "status", "message", "hint"} <= set(payload["checks"][0])
    assert any(check["name"] == "Python" for check in payload["checks"])
    assert "[OK]" not in result.output

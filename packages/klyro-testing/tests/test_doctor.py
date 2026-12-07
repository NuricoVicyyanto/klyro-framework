from __future__ import annotations

from pathlib import Path

from klyro import Application
from klyro_testing import CheckResult, Doctor, DoctorReport


async def test_doctor_environment_and_project_checks(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
    report = await Doctor(None, project_root=tmp_path).run()

    names = {check.name for check in report.checks}
    assert "Python" in names
    assert "Klyro" in names
    assert "Project" in names
    assert report.exit_code == 0
    assert "[OK] Python" in report.render()
    assert isinstance(report.checks[0], CheckResult)
    assert isinstance(report, DoctorReport)


async def test_doctor_checks_application_configuration_and_services(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
    app = Application(
        config={
            "app": {"name": "demo", "env": "testing", "debug": "true"},
            "server": {"host": "127.0.0.1", "port": 8000},
        }
    )
    report = await Doctor(app, project_root=tmp_path).run()

    names = {check.name for check in report.checks}
    assert "Config app.name" in names
    assert "Config server.port" in names
    assert "Trusted hosts" in names
    assert report.exit_code == 0
    assert "secret" not in report.render().lower()

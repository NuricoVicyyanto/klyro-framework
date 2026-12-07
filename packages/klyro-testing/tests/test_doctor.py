from __future__ import annotations

from pathlib import Path

from klyro import Application
from klyro_testing import CheckResult, Doctor, DoctorReport
from klyro_testing.doctor import validate_production_config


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


async def test_strict_production_config_validation() -> None:
    from klyro import Environment

    environment = Environment(profile="production", environ={})
    app = Application(
        config={
            "app": {"name": "prod", "key": "a-strong-secret-key"},
            "server": {"host": "127.0.0.1", "port": 8000},
            "database": {
                "default": "default",
                "connections": {
                    "default": {"url": "postgresql+asyncpg://user:pass@db.example.com/app"}
                },
            },
            "security": {
                "trusted_hosts": ("example.com",),
                "session": {"cookie_secure": "true"},
                "csrf": {"enabled": "true"},
                "rate_limit": {"enabled": "true"},
            },
        },
        environment=environment,
    )
    checks = validate_production_config(app)
    assert not [check for check in checks if check.status == "error"]

    weak = Application(
        config={
            "app": {"name": "prod"},
            "security": {"csrf": {"enabled": "false"}, "rate_limit": {"enabled": "false"}},
        },
        environment=environment,
    )
    failed = {check.name for check in validate_production_config(weak) if check.status == "error"}
    assert {"Application key", "CSRF", "Rate limiting", "Trusted hosts"} <= failed

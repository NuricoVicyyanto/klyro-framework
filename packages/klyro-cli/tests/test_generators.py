from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from klyro_cli.generators import (
    GENERATOR_SPECS,
    GeneratorError,
    generate,
    locate_project_root,
    to_pascal_case,
    to_snake_case,
)
from klyro_cli.main import cli
from klyro_cli.project import create_project

runner = CliRunner()


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    current = tmp_path / "demo"
    create_project("demo", cwd=tmp_path)
    monkeypatch.chdir(current)
    return current


@pytest.mark.parametrize(
    ("kind", "name", "relative", "class_name"),
    [
        ("controller", "billing", "app/controllers/billing_controller.py", "BillingController"),
        ("service", "billing", "app/services/billing_service.py", "BillingService"),
        ("middleware", "audit", "app/middleware/audit_middleware.py", "AuditMiddleware"),
        (
            "provider",
            "billing",
            "app/providers/billing_service_provider.py",
            "BillingServiceProvider",
        ),
        ("exception", "payment", "app/exceptions/payment_exception.py", "PaymentException"),
        ("model", "note", "app/models/note.py", "Note"),
        ("policy", "user", "app/policies/user_policy.py", "UserPolicy"),
    ],
)
def test_generator_commands_create_valid_files(
    project: Path,
    kind: str,
    name: str,
    relative: str,
    class_name: str,
) -> None:
    result = runner.invoke(cli, [f"make:{kind}", name])

    assert result.exit_code == 0, result.output
    path = project / relative
    assert path.is_file()
    source = path.read_text(encoding="utf-8")
    assert f"class {class_name}" in source
    assert "__CLASS_NAME__" not in source
    compile(source, str(path), "exec")
    assert f"Created {relative}" in result.output
    assert class_name in result.output


def test_existing_files_are_protected_and_force_overwrites(project: Path) -> None:
    first = runner.invoke(cli, ["make:controller", "forced"])
    second = runner.invoke(cli, ["make:controller", "forced"])
    forced = runner.invoke(cli, ["make:controller", "forced", "--force"])

    assert first.exit_code == 0
    assert second.exit_code != 0
    assert "already exists" in second.output
    assert "--force" in second.output
    assert forced.exit_code == 0, forced.output
    assert "Updated app/controllers/forced_controller.py" in forced.output


def test_generator_naming_handles_suffixes_and_separators(project: Path) -> None:
    controller = runner.invoke(cli, ["make:controller", "user_profile"])
    provider = runner.invoke(cli, ["make:provider", "ReportsServiceProvider"])

    assert controller.exit_code == 0, controller.output
    assert provider.exit_code == 0, provider.output
    assert (project / "app/controllers/user_profile_controller.py").is_file()
    assert "class UserProfileController" in (
        project / "app/controllers/user_profile_controller.py"
    ).read_text(encoding="utf-8")
    assert "class ReportsServiceProvider" in (
        project / "app/providers/reports_service_provider.py"
    ).read_text(encoding="utf-8")


def test_interactive_name_prompt(project: Path) -> None:
    result = runner.invoke(cli, ["make:service"], input="Interactive\n")

    assert result.exit_code == 0, result.output
    assert (project / "app/services/interactive_service.py").is_file()
    assert "InteractiveService" in result.output


def test_non_interactive_mode_requires_name(project: Path) -> None:
    result = runner.invoke(cli, ["make:exception", "--no-interaction"])

    assert result.exit_code != 0
    assert "required in non-interactive mode" in result.output


def test_invalid_names_are_rejected(project: Path) -> None:
    for name in ("1invalid", "bad/name", "bad name"):
        result = runner.invoke(cli, ["make:controller", name])
        assert result.exit_code != 0
        assert "Names must start" in result.output


def test_generators_run_from_subdirectories(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    nested = project / "app" / "services" / "nested"
    nested.mkdir()
    monkeypatch.chdir(nested)

    result = runner.invoke(cli, ["make:service", "nested"])

    assert result.exit_code == 0, result.output
    assert (project / "app/services/nested_service.py").is_file()


def test_generators_require_a_klyro_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(cli, ["make:controller", "missing"])

    assert result.exit_code != 0
    assert "Not inside a Klyro application" in result.output
    with pytest.raises(GeneratorError, match="Not inside"):
        generate("controller", "missing", project_root=tmp_path)


def test_generator_api_reports_unknown_kinds(project: Path) -> None:
    with pytest.raises(GeneratorError, match="Unknown generator"):
        generate("unknown", "Thing")


def test_name_helpers() -> None:
    assert to_pascal_case("user_profile") == "UserProfile"
    assert to_pascal_case("user-profile") == "UserProfile"
    assert to_pascal_case("UserProfile") == "UserProfile"
    assert to_snake_case("UserProfile") == "user_profile"
    assert to_snake_case("AuditMiddleware") == "audit_middleware"
    assert set(GENERATOR_SPECS) == {
        "controller",
        "service",
        "middleware",
        "provider",
        "exception",
        "model",
        "policy",
    }


def test_project_root_discovery_uses_nearest_project(project: Path) -> None:
    nested = project / "app" / "controllers"
    nested.mkdir(exist_ok=True)

    assert locate_project_root(nested / "file.py") == project


def test_make_auth_generates_scaffold_and_protects_files(project: Path) -> None:
    first = runner.invoke(cli, ["make:auth"])
    second = runner.invoke(cli, ["make:auth"])

    assert first.exit_code == 0, first.output
    for relative in (
        "config/security.py",
        "app/models/user.py",
        "app/models/security.py",
        "app/providers/auth_service_provider.py",
        "app/policies/user_policy.py",
    ):
        path = project / relative
        assert path.is_file(), relative
        compile(path.read_text(encoding="utf-8"), str(path), "exec")
        assert relative in first.output

    assert second.exit_code != 0
    assert "already exist" in second.output
    assert "--force" in second.output

    forced = runner.invoke(cli, ["make:auth", "--force"])
    assert forced.exit_code == 0, forced.output
    assert "Updated config/security.py" in forced.output


def test_make_policy_generates_valid_policy(project: Path) -> None:
    result = runner.invoke(cli, ["make:policy", "PostPolicy"])

    assert result.exit_code == 0, result.output
    path = project / "app/policies/post_policy.py"
    source = path.read_text(encoding="utf-8")
    assert "class PostPolicy(Policy)" in source
    compile(source, str(path), "exec")

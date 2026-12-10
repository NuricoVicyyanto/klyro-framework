from __future__ import annotations

import importlib
import inspect
import tomllib
from pathlib import Path

from klyro import Application, Container, Request, ServiceProvider
from klyro_cli.commands import create_default_registry

ROOT = Path(__file__).resolve().parents[2]

PACKAGES = {
    "klyro": "klyro-core",
    "klyro_api": "klyro-api",
    "klyro_cli": "klyro-cli",
    "klyro_database": "klyro-database",
    "klyro_infrastructure": "klyro-infrastructure",
    "klyro_security": "klyro-security",
    "klyro_testing": "klyro-testing",
    "klyro_view": "klyro-view",
    "klyro_vite": "klyro-vite",
}

EXPECTED_COMMANDS = {
    "new",
    "install",
    "serve",
    "route:list",
    "make:controller",
    "make:model",
    "make:migration",
    "migrate",
    "test",
    "doctor",
    "config:check",
    "benchmark",
    "queue:work",
}


def test_every_public_export_is_importable() -> None:
    for module_name in PACKAGES:
        module = importlib.import_module(module_name)
        exported = getattr(module, "__all__", None)
        assert exported, f"{module_name} must declare __all__"
        assert len(exported) == len(set(exported)), f"{module_name} has duplicate exports"
        for name in exported:
            assert hasattr(module, name), f"{module_name}.{name} is missing"
            if not name.startswith("__"):
                assert not name.startswith("_"), f"{module_name}.{name} is private"


def test_all_distributions_share_the_release_version() -> None:
    root = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert root["project"]["version"] == "1.1.0"

    for distribution in PACKAGES.values():
        pyproject = tomllib.loads(
            (ROOT / "packages" / distribution / "pyproject.toml").read_text(encoding="utf-8")
        )
        assert pyproject["project"]["version"] == "1.1.0"
        assert "Development Status :: 5 - Production/Stable" in pyproject["project"]["classifiers"]

    template_text = (
        ROOT
        / "packages"
        / "klyro-cli"
        / "src"
        / "klyro_cli"
        / "templates"
        / "project"
        / "pyproject.toml"
    ).read_text(encoding="utf-8")
    template = tomllib.loads(template_text.replace("__KLYRO_SOURCES__", ""))
    assert template["project"]["version"] == "1.1.0"
    for dependency in template["project"]["dependencies"]:
        if dependency.startswith("klyro-"):
            assert ">=1.1.0,<2.0.0" in dependency

    for module_name in PACKAGES:
        module = importlib.import_module(module_name)
        assert module.__version__ == "1.1.0"


def test_core_public_signatures_remain_stable() -> None:
    assert list(inspect.signature(Application.handle_request).parameters) == ["self", "request"]
    assert "middleware" in inspect.signature(Application.add_middleware).parameters
    assert "lifetime" in inspect.signature(Application.register_service).parameters
    assert inspect.iscoroutinefunction(Application.start)
    assert inspect.iscoroutinefunction(Application.shutdown)

    resolve = inspect.signature(Container.resolve)
    assert "abstract" in resolve.parameters
    assert (
        inspect.signature(Request.from_scope).parameters["scope"].kind
        is inspect.Parameter.POSITIONAL_OR_KEYWORD
    )
    assert inspect.isclass(ServiceProvider)


def test_cli_exposes_the_documented_workflow() -> None:
    names = set(create_default_registry().names)
    assert names >= EXPECTED_COMMANDS


def test_documentation_links_resolve() -> None:
    import re

    pattern = re.compile(r"\]\(([^)]+)\)")
    missing: list[str] = []
    files = [
        path
        for path in ROOT.rglob("*.md")
        if not any(part in {".venv", ".git", "node_modules", "__pycache__"} for part in path.parts)
    ]
    for path in files:
        for raw in pattern.findall(path.read_text(encoding="utf-8")):
            target = raw.split("#", 1)[0].strip()
            if not target or target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            if not (path.parent / target).resolve().exists():
                missing.append(f"{path.relative_to(ROOT)} -> {raw}")
    assert not missing, "Broken documentation links:\n" + "\n".join(missing)

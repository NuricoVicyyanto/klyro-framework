from __future__ import annotations

import json
import re
import shutil
import tempfile
import tomllib
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.resources import as_file, files
from pathlib import Path

import klyro
import klyro_api
import klyro_cli
import klyro_database
import klyro_infrastructure
import klyro_security
import klyro_testing
import klyro_view
import klyro_vite

__all__ = ["ProjectGenerationError", "create_project", "validate_project_name"]

_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
_CORE_DISTRIBUTION = "klyro-core"
_CLI_DISTRIBUTION = "klyro-cli"
_DATABASE_DISTRIBUTION = "klyro-database"
_INFRASTRUCTURE_DISTRIBUTION = "klyro-infrastructure"
_SECURITY_DISTRIBUTION = "klyro-security"
_VIEW_DISTRIBUTION = "klyro-view"
_API_DISTRIBUTION = "klyro-api"
_VITE_DISTRIBUTION = "klyro-vite"
_TESTING_DISTRIBUTION = "klyro-testing"


class ProjectGenerationError(Exception):
    """Raised when a project cannot be generated safely."""


def validate_project_name(name: str) -> str:
    """Validate and return a project name.

    Names must start with a letter and contain only letters, digits, hyphens,
    and underscores. This keeps directory names and distribution names valid.
    """
    if not name or not _NAME_PATTERN.fullmatch(name):
        raise ProjectGenerationError(
            "Project names must start with a letter and contain only letters, "
            "digits, hyphens, and underscores"
        )
    return name


@contextmanager
def _template_directory() -> Iterator[Path]:
    resource = files("klyro_cli").joinpath("templates", "project")
    with as_file(resource) as path:
        if not path.is_dir():
            raise ProjectGenerationError(f"Project template is missing at {path}")
        yield path


def _project_root_for(package_file: str, distribution_name: str) -> Path | None:
    """Return a source checkout root when the package is installed editably."""
    package_init = Path(package_file).resolve()
    try:
        root = package_init.parents[2]
    except IndexError:
        return None
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return None
    try:
        metadata = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None
    project = metadata.get("project")
    if not isinstance(project, dict) or project.get("name") != distribution_name:
        return None
    src = root / "src"
    return root if src.is_dir() else None


def _local_sources() -> dict[str, Path]:
    roots: dict[str, Path] = {}
    core_root = _project_root_for(klyro.__file__, _CORE_DISTRIBUTION)
    cli_root = _project_root_for(klyro_cli.__file__, _CLI_DISTRIBUTION)
    database_root = _project_root_for(klyro_database.__file__, _DATABASE_DISTRIBUTION)
    infrastructure_root = _project_root_for(
        klyro_infrastructure.__file__, _INFRASTRUCTURE_DISTRIBUTION
    )
    security_root = _project_root_for(klyro_security.__file__, _SECURITY_DISTRIBUTION)
    view_root = _project_root_for(klyro_view.__file__, _VIEW_DISTRIBUTION)
    api_root = _project_root_for(klyro_api.__file__, _API_DISTRIBUTION)
    vite_root = _project_root_for(klyro_vite.__file__, _VITE_DISTRIBUTION)
    testing_root = _project_root_for(klyro_testing.__file__, _TESTING_DISTRIBUTION)
    if core_root is not None:
        roots[_CORE_DISTRIBUTION] = core_root
    if cli_root is not None:
        roots[_CLI_DISTRIBUTION] = cli_root
    if database_root is not None:
        roots[_DATABASE_DISTRIBUTION] = database_root
    if infrastructure_root is not None:
        roots[_INFRASTRUCTURE_DISTRIBUTION] = infrastructure_root
    if security_root is not None:
        roots[_SECURITY_DISTRIBUTION] = security_root
    if view_root is not None:
        roots[_VIEW_DISTRIBUTION] = view_root
    if api_root is not None:
        roots[_API_DISTRIBUTION] = api_root
    if vite_root is not None:
        roots[_VITE_DISTRIBUTION] = vite_root
    if testing_root is not None:
        roots[_TESTING_DISTRIBUTION] = testing_root
    return roots


def _render_sources(roots: dict[str, Path]) -> str:
    if not roots:
        return ""
    lines = ["[tool.uv.sources]"]
    for distribution, root in roots.items():
        rendered_path = json.dumps(root.as_posix())
        lines.append(f"{distribution} = {{ path = {rendered_path}, editable = true }}")
    return "\n".join(lines)


def _replace_placeholders(directory: Path, name: str) -> None:
    sources = _render_sources(_local_sources())
    replacements = {
        "__PROJECT_NAME__": name,
        "__KLYRO_SOURCES__": sources,
    }
    for path in directory.rglob("*"):
        if not path.is_file():
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for placeholder, replacement in replacements.items():
            content = content.replace(placeholder, replacement)
        path.write_text(content, encoding="utf-8", newline="\n")


def create_project(
    name: str,
    *,
    directory: Path | None = None,
    cwd: Path | None = None,
) -> Path:
    """Generate a Klyro project and return its resolved directory.

    Args:
        name: Valid project name.
        directory: Explicit destination. When omitted, ``cwd / name`` is used.
        cwd: Base directory for relative destinations. Defaults to the process
            working directory.

    Raises:
        ProjectGenerationError: For invalid names, non-empty destinations, or
            template failures.
    """
    validate_project_name(name)
    base = Path.cwd() if cwd is None else cwd
    target = Path(directory) if directory is not None else base / name
    if not target.is_absolute():
        target = base / target
    target = target.resolve()

    if target.exists():
        if not target.is_dir():
            raise ProjectGenerationError(f"Destination is not a directory: {target}")
        if any(target.iterdir()):
            raise ProjectGenerationError(f"Destination directory is not empty: {target}")

    parent = target.parent
    parent.mkdir(parents=True, exist_ok=True)

    try:
        with tempfile.TemporaryDirectory(prefix=".klyro-project-", dir=parent) as temp:
            staging = Path(temp) / "project"
            with _template_directory() as template:
                shutil.copytree(
                    template,
                    staging,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
                )
            _replace_placeholders(staging, name)
            if target.exists():
                target.rmdir()
            shutil.move(str(staging), str(target))
    except ProjectGenerationError:
        raise
    except OSError as exc:
        raise ProjectGenerationError(f"Could not create project at {target}: {exc}") from exc

    return target

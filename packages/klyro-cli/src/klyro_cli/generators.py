from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

__all__ = [
    "GENERATOR_SPECS",
    "AuthScaffold",
    "GeneratedArtifact",
    "GeneratorError",
    "GeneratorSpec",
    "generate",
    "generate_auth",
    "generate_view",
    "locate_project_root",
    "to_pascal_case",
    "to_snake_case",
]

_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
_VIEW_SEGMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
_WORD_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


class GeneratorError(Exception):
    """Raised when a generator cannot safely produce a file."""


@dataclass(frozen=True, slots=True)
class GeneratorSpec:
    """Path, naming, and template metadata for a generator."""

    kind: str
    directory: str
    suffix: str
    template: str
    hint: str


@dataclass(frozen=True, slots=True)
class AuthScaffold:
    """The generated authentication scaffold files."""

    artifacts: tuple[GeneratedArtifact, ...]
    overwritten: bool

    @property
    def paths(self) -> tuple[str, ...]:
        return tuple(artifact.relative_path for artifact in self.artifacts)


@dataclass(frozen=True, slots=True)
class GeneratedArtifact:
    """The result of a successful generator run."""

    kind: str
    path: Path
    project_root: Path
    class_name: str
    overwritten: bool
    hint: str

    @property
    def relative_path(self) -> str:
        """The generated file path relative to the project root."""
        return self.path.relative_to(self.project_root).as_posix()


GENERATOR_SPECS: dict[str, GeneratorSpec] = {
    "controller": GeneratorSpec(
        kind="controller",
        directory="app/controllers",
        suffix="Controller",
        template="controller.py.tmpl",
        hint='Register with app.controller("/prefix", {class_name}).',
    ),
    "service": GeneratorSpec(
        kind="service",
        directory="app/services",
        suffix="Service",
        template="service.py.tmpl",
        hint="Register with app.register_service({class_name}).",
    ),
    "middleware": GeneratorSpec(
        kind="middleware",
        directory="app/middleware",
        suffix="Middleware",
        template="middleware.py.tmpl",
        hint="Register with application.add_middleware({class_name}()).",
    ),
    "provider": GeneratorSpec(
        kind="provider",
        directory="app/providers",
        suffix="ServiceProvider",
        template="provider.py.tmpl",
        hint="Register with app.register_provider({class_name}).",
    ),
    "exception": GeneratorSpec(
        kind="exception",
        directory="app/exceptions",
        suffix="Exception",
        template="exception.py.tmpl",
        hint="Raise {class_name} and add a handler with app.add_exception_handler(...).",
    ),
    "model": GeneratorSpec(
        kind="model",
        directory="app/models",
        suffix="",
        template="model.py.tmpl",
        hint="Create a migration with klyro make:migration create_{table_name}_table.",
    ),
    "resource": GeneratorSpec(
        kind="resource",
        directory="app/resources",
        suffix="Resource",
        template="resource.py.tmpl",
        hint="Use {class_name} in an API controller response.",
    ),
    "api_controller": GeneratorSpec(
        kind="api_controller",
        directory="app/controllers/api",
        suffix="Controller",
        template="api_controller.py.tmpl",
        hint="Register the controller with app.controller_action or app.controller.",
    ),
    "policy": GeneratorSpec(
        kind="policy",
        directory="app/policies",
        suffix="Policy",
        template="policy.py.tmpl",
        hint="Register with app.container.resolve(AuthorizationManager).policy({class_name}).",
    ),
}

_AUTH_FILES: tuple[tuple[str, str, str], ...] = (
    ("config/security.py", "auth/config_security.py.tmpl", "SecurityConfig"),
    ("app/models/user.py", "auth/user_model.py.tmpl", "User"),
    ("app/models/security.py", "auth/security_models.py.tmpl", "SecurityModels"),
    (
        "app/providers/auth_service_provider.py",
        "auth/auth_service_provider.py.tmpl",
        "AuthServiceProvider",
    ),
    ("app/policies/user_policy.py", "policy.py.tmpl", "UserPolicy"),
)


def _words(value: str) -> list[str]:
    spaced = _WORD_BOUNDARY.sub(" ", value.replace("-", " ").replace("_", " "))
    return [part for part in spaced.split() if part]


def to_pascal_case(value: str) -> str:
    """Convert snake, kebab, or mixed-case input to PascalCase."""
    return "".join(word[0].upper() + word[1:].lower() for word in _words(value))


def to_snake_case(value: str) -> str:
    """Convert Pascal or mixed-case input to snake_case."""
    return "_".join(word.lower() for word in _words(value))


def _validate_name(name: str) -> None:
    if not name or not _NAME_PATTERN.fullmatch(name):
        raise GeneratorError(
            "Names must start with a letter and contain only letters, digits, "
            "hyphens, and underscores"
        )


def _class_name(kind: str, name: str) -> str:
    spec = GENERATOR_SPECS[kind]
    pascal = to_pascal_case(name)
    if not pascal.endswith(spec.suffix):
        pascal = f"{pascal}{spec.suffix}"
    return pascal


def locate_project_root(start: str | Path | None = None) -> Path:
    """Find the nearest generated Klyro project root.

    A project root contains ``pyproject.toml``, ``bootstrap/app.py``, and an
    ``app/`` directory. This allows generator commands to run from subdirectories.
    """
    current = Path.cwd() if start is None else Path(start)
    current = current.resolve()
    if current.is_file():
        current = current.parent
    for candidate in (current, *current.parents):
        if (
            (candidate / "pyproject.toml").is_file()
            and (candidate / "bootstrap" / "app.py").is_file()
            and (candidate / "app").is_dir()
        ):
            return candidate
    raise GeneratorError(
        "Not inside a Klyro application. Run this command from a generated project."
    )


def _table_name(class_name: str) -> str:
    base = to_snake_case(class_name)
    if base.endswith("y"):
        return f"{base[:-1]}ies"
    if base.endswith(("s", "x", "z", "ch", "sh")):
        return f"{base}es"
    return f"{base}s"


def _validate_view_name(name: str) -> str:
    value = name.strip().replace("\\", "/").strip("/")
    if value.endswith(".html"):
        value = value[:-5]
    parts = value.split("/")
    if not value or any(not _VIEW_SEGMENT.fullmatch(part) for part in parts):
        raise GeneratorError(
            "View names must be relative paths made of letters, digits, underscores, and hyphens"
        )
    if any(part in {".", ".."} for part in parts):
        raise GeneratorError("View names cannot contain '.' or '..' segments")
    return "/".join(parts)


def _render_template(template: str, class_name: str = "") -> str:
    resource = files("klyro_cli").joinpath("templates", "generators", template)
    source = resource.read_text(encoding="utf-8")
    return source.replace("__CLASS_NAME__", class_name).replace(
        "__TABLE_NAME__", _table_name(class_name) if class_name else ""
    )


def _render(spec: GeneratorSpec, class_name: str) -> str:
    return _render_template(spec.template, class_name)


def _write_atomic(path: Path, source: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.stem}-",
        suffix=".tmp",
        dir=path.parent,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(source)
        os.replace(temporary_name, path)
    except BaseException:
        Path(temporary_name).unlink(missing_ok=True)
        raise


def generate(
    kind: str,
    name: str,
    *,
    project_root: str | Path | None = None,
    force: bool = False,
) -> GeneratedArtifact:
    """Generate one application file and return its metadata.

    Existing files are protected unless ``force`` is true. Generated source is
    compiled before it is written.
    """
    spec = GENERATOR_SPECS.get(kind)
    if spec is None:
        supported = ", ".join(sorted(GENERATOR_SPECS))
        raise GeneratorError(f"Unknown generator {kind!r}; supported: {supported}")
    _validate_name(name)

    root = locate_project_root(project_root)
    class_name = _class_name(kind, name)
    target = root / spec.directory / f"{to_snake_case(class_name)}.py"
    overwritten = target.exists()
    if overwritten and not force:
        raise GeneratorError(
            f"{target.relative_to(root).as_posix()} already exists; use --force to overwrite"
        )

    source = _render(spec, class_name)
    try:
        compile(source, str(target), "exec")
    except SyntaxError as exc:
        raise GeneratorError(f"Generated source for {class_name} is invalid: {exc}") from exc

    try:
        _write_atomic(target, source)
    except OSError as exc:
        raise GeneratorError(f"Could not write {target}: {exc}") from exc

    return GeneratedArtifact(
        kind=kind,
        path=target,
        project_root=root,
        class_name=class_name,
        overwritten=overwritten,
        hint=spec.hint.format(class_name=class_name, table_name=_table_name(class_name)),
    )


def generate_view(
    name: str,
    *,
    project_root: str | Path | None = None,
    force: bool = False,
) -> GeneratedArtifact:
    """Generate a template under resources/views/pages."""
    root = locate_project_root(project_root)
    relative = _validate_view_name(name)
    target = root / "resources" / "views" / "pages" / f"{relative}.html"
    overwritten = target.exists()
    if overwritten and not force:
        raise GeneratorError(
            f"{target.relative_to(root).as_posix()} already exists; use --force to overwrite"
        )
    title = relative.replace("/", " ").replace("-", " ").replace("_", " ").title()
    source = _render_template("view.py.tmpl").replace("__TITLE__", title)
    try:
        _write_atomic(target, source)
    except OSError as exc:
        raise GeneratorError(f"Could not write {target}: {exc}") from exc
    return GeneratedArtifact(
        kind="view",
        path=target,
        project_root=root,
        class_name=title,
        overwritten=overwritten,
        hint="Render this view with ViewEngine.render or the View facade.",
    )


def generate_auth(
    *,
    project_root: str | Path | None = None,
    force: bool = False,
) -> AuthScaffold:
    """Generate a minimal authentication scaffold without overwriting by default."""
    root = locate_project_root(project_root)
    targets = [
        (root / relative, template, class_name) for relative, template, class_name in _AUTH_FILES
    ]
    preexisting = {target for target, _, _ in targets if target.exists()}
    existing = [target.relative_to(root).as_posix() for target in preexisting]
    if existing and not force:
        joined = ", ".join(sorted(existing))
        raise GeneratorError(
            f"Auth scaffold files already exist: {joined}; use --force to overwrite"
        )

    rendered: list[tuple[Path, str, str]] = []
    for target, template, class_name in targets:
        source = _render_template(template, class_name)
        try:
            compile(source, str(target), "exec")
        except SyntaxError as exc:
            raise GeneratorError(f"Generated source for {target.name} is invalid: {exc}") from exc
        rendered.append((target, source, class_name))

    artifacts: list[GeneratedArtifact] = []
    for target, source, class_name in rendered:
        try:
            _write_atomic(target, source)
        except OSError as exc:
            raise GeneratorError(f"Could not write {target}: {exc}") from exc
        artifacts.append(
            GeneratedArtifact(
                kind="auth",
                path=target,
                project_root=root,
                class_name=class_name,
                overwritten=target in preexisting,
                hint="Register AuthServiceProvider from app.providers at bootstrap.",
            )
        )
    return AuthScaffold(artifacts=tuple(artifacts), overwritten=bool(existing))

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any

from klyro import Application

__all__ = ["ApplicationLoadError", "load_application"]


class ApplicationLoadError(Exception):
    """Raised when a ``module:attribute`` import cannot produce an Application."""


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


_PROTECTED_MODULES = frozenset({"klyro", "klyro_cli"})


def _evict_module_tree(name: str, root: Path) -> None:
    if name in _PROTECTED_MODULES:
        return
    cached = sys.modules.get(name)
    if cached is None:
        return
    cached_file = getattr(cached, "__file__", None)
    if cached_file is None or _is_within(Path(cached_file), root):
        return
    for module_name in list(sys.modules):
        if module_name == name or module_name.startswith(f"{name}."):
            del sys.modules[module_name]


def _evict_foreign_modules(module_path: str, root: Path) -> None:
    """Evict cached top-level modules that belong to a different project."""
    top_level_names = {module_path.split(".", 1)[0]}
    for entry in root.iterdir():
        if entry.is_dir() and (entry / "__init__.py").is_file():
            top_level_names.add(entry.name)
        elif entry.is_file() and entry.suffix == ".py" and entry.stem != "__init__":
            top_level_names.add(entry.stem)
    for name in top_level_names:
        _evict_module_tree(name, root)


def load_application(import_string: str, project_root: Path) -> Application:
    """Import and validate an application from ``module:attribute``.

    The project root is added to ``sys.path`` so generated ``bootstrap``,
    ``routes``, ``config``, and ``app`` packages resolve from the project rather
    than from unrelated installed packages. Cached modules imported from a
    different project are evicted before import.

    Args:
        import_string: An import path such as ``bootstrap.app:app``. Dotted
            attributes after the colon are supported.
        project_root: The directory that should be treated as the project root.

    Raises:
        ApplicationLoadError: For malformed import strings, import failures,
            missing attributes, or non-Application values.
    """
    module_path, separator, attribute_path = import_string.partition(":")
    module_path = module_path.strip()
    attribute_path = attribute_path.strip()
    if not separator or not module_path or not attribute_path:
        raise ApplicationLoadError(
            f'Invalid application path {import_string!r}; expected "module:attribute"'
        )

    root = project_root.resolve()
    if not root.is_dir():
        raise ApplicationLoadError(f"Project root does not exist or is not a directory: {root}")
    root_string = str(root)
    if root_string not in sys.path:
        sys.path.insert(0, root_string)

    _evict_foreign_modules(module_path, root)
    importlib.invalidate_caches()

    try:
        module = importlib.import_module(module_path)
    except Exception as exc:
        raise ApplicationLoadError(
            f"Could not import module {module_path!r} from {root}: {type(exc).__name__}: {exc}"
        ) from exc

    module_file = getattr(module, "__file__", None)
    if module_file is not None and not _is_within(Path(module_file), root):
        raise ApplicationLoadError(
            f"Module {module_path!r} was imported from {module_file!r}, "
            f"outside the project root {root}"
        )

    value: Any = module
    for attribute in attribute_path.split("."):
        try:
            value = getattr(value, attribute)
        except AttributeError as exc:
            raise ApplicationLoadError(
                f"Application attribute {attribute_path!r} not found in {module_path!r}"
            ) from exc

    if not isinstance(value, Application):
        raise ApplicationLoadError(
            f"{import_string!r} resolved to {type(value).__name__}, not a Klyro Application"
        )
    return value

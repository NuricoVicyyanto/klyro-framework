from __future__ import annotations

from pathlib import Path

import pytest

from klyro_cli.loader import ApplicationLoadError, load_application
from klyro_cli.project import create_project


def test_invalid_import_string() -> None:
    with pytest.raises(ApplicationLoadError, match="expected"):
        load_application("invalid", Path.cwd())


def test_missing_module(tmp_path: Path) -> None:
    with pytest.raises(ApplicationLoadError, match="Could not import module"):
        load_application("does_not_exist:app", tmp_path)


def test_missing_attribute(tmp_path: Path) -> None:
    (tmp_path / "simple.py").write_text("value = 1\n", encoding="utf-8")

    with pytest.raises(ApplicationLoadError, match="attribute"):
        load_application("simple:app", tmp_path)


def test_non_application_value(tmp_path: Path) -> None:
    (tmp_path / "simple.py").write_text("app = 'not an application'\n", encoding="utf-8")

    with pytest.raises(ApplicationLoadError, match="not a Klyro Application"):
        load_application("simple:app", tmp_path)


def test_import_failure_is_wrapped(tmp_path: Path) -> None:
    (tmp_path / "broken.py").write_text("raise RuntimeError('broken import')\n", encoding="utf-8")

    with pytest.raises(ApplicationLoadError, match="broken import"):
        load_application("broken:app", tmp_path)


def test_module_outside_project_root_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ApplicationLoadError, match="outside the project root"):
        load_application("klyro:Application", tmp_path)


def test_dotted_attributes_are_supported(tmp_path: Path) -> None:
    (tmp_path / "container.py").write_text(
        """
from klyro import Application

app = Application()


class Holder:
    pass


Holder.app = app
""".lstrip(),
        encoding="utf-8",
    )

    application = load_application("container:Holder.app", tmp_path)

    assert application.router.routes == ()


def test_projects_are_isolated_when_loaded_sequentially(tmp_path: Path) -> None:
    first = create_project("first-app", cwd=tmp_path)
    second = create_project("second-app", cwd=tmp_path)

    first_application = load_application("bootstrap.app:app", first)
    second_application = load_application("bootstrap.app:app", second)

    assert first_application.config.get_str("app.name") == "first-app"
    assert second_application.config.get_str("app.name") == "second-app"
    assert first_application is not second_application


def test_missing_project_root(tmp_path: Path) -> None:
    with pytest.raises(ApplicationLoadError, match="Project root"):
        load_application("bootstrap.app:app", tmp_path / "missing")

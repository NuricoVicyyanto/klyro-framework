from __future__ import annotations

import sys
from pathlib import Path

import pytest

from klyro import Config, ConfigurationError, ConfigurationLoader, Environment


def write_module(directory: Path, name: str, source: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(source, encoding="utf-8")
    return path


def test_configuration_is_loaded_into_namespaces(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    write_module(
        config_dir,
        "app.py",
        """
CONFIG = {"name": "Klyro", "debug": "false", "nested": {"value": 1}}
ENVIRONMENTS = {
    "testing": {"debug": "true"},
    "production": {"nested": {"value": 2}},
}
""".lstrip(),
    )
    write_module(
        config_dir,
        "server.py",
        'CONFIG = {"host": "127.0.0.1", "port": "8000"}\n',
    )

    config = ConfigurationLoader(config_dir).load()

    assert isinstance(config, Config)
    assert config.get_str("app.name") == "Klyro"
    assert config.get_bool("app.debug") is False
    assert config.get_int("server.port") == 8000
    assert config.get_int("app.nested.value") == 1
    assert config.namespace("app").get_str("name") == "Klyro"


def test_environment_overlays_are_applied(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    write_module(
        config_dir,
        "app.py",
        """
CONFIG = {"name": "Klyro", "nested": {"one": 1, "two": 2}}
ENVIRONMENTS = {"production": {"nested": {"two": 20, "three": 30}}}
""".lstrip(),
    )

    config = ConfigurationLoader(config_dir, profile="production").load()

    assert config.get_int("app.nested.one") == 1
    assert config.get_int("app.nested.two") == 20
    assert config.get_int("app.nested.three") == 30


def test_environment_instance_selects_profile(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    write_module(
        config_dir,
        "app.py",
        'CONFIG = {"debug": "false"}\nENVIRONMENTS = {"testing": {"debug": "true"}}\n',
    )
    environment = Environment(profile="testing", env_file=tmp_path / ".env", environ={})

    config = ConfigurationLoader(config_dir, environment=environment).load()

    assert config.get_bool("app.debug") is True


def test_required_configuration_is_validated(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    write_module(config_dir, "app.py", 'CONFIG = {"name": "Klyro"}\n')

    config = ConfigurationLoader(
        config_dir,
        required={"app.name": (str, bytes)},
    ).load()
    assert config.get_str("app.name") == "Klyro"

    with pytest.raises(ConfigurationError, match="Missing required configuration"):
        ConfigurationLoader(config_dir, required={"app.missing": str}).load()
    with pytest.raises(ConfigurationError, match="must be"):
        ConfigurationLoader(config_dir, required={"app.name": int}).load()


def test_loader_caches_until_cleared(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    module = write_module(config_dir, "app.py", 'CONFIG = {"name": "one"}\n')
    loader = ConfigurationLoader(config_dir)

    first = loader.load()
    module.write_text('CONFIG = {"name": "two"}\n', encoding="utf-8")
    cached = loader.load()

    assert cached is first
    assert cached.get_str("app.name") == "one"

    loader.clear_cache()
    reloaded = loader.load()

    assert reloaded is not first
    assert reloaded.get_str("app.name") == "two"


def test_cache_can_be_disabled(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    module = write_module(config_dir, "app.py", 'CONFIG = {"name": "one"}\n')
    loader = ConfigurationLoader(config_dir, cache=False)

    first = loader.load()
    module.write_text('CONFIG = {"name": "two"}\n', encoding="utf-8")
    second = loader.load()

    assert first.get_str("app.name") == "one"
    assert second.get_str("app.name") == "two"


def test_loader_rejects_invalid_configuration(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    config_dir.mkdir()

    with pytest.raises(ConfigurationError, match="does not exist"):
        ConfigurationLoader(tmp_path / "missing").load()
    with pytest.raises(ConfigurationError, match="No configuration modules"):
        ConfigurationLoader(config_dir).load()

    write_module(config_dir, "app.py", "VALUE = 1\n")
    with pytest.raises(ConfigurationError, match="CONFIG mapping"):
        ConfigurationLoader(config_dir).load()

    write_module(config_dir, "app.py", "CONFIG = []\n")
    with pytest.raises(ConfigurationError, match="must be a mapping"):
        ConfigurationLoader(config_dir).load()

    write_module(config_dir, "app.py", "CONFIG = {}\nENVIRONMENTS = []\n")
    with pytest.raises(ConfigurationError, match="ENVIRONMENTS"):
        ConfigurationLoader(config_dir).load()

    write_module(
        config_dir,
        "app.py",
        'CONFIG = {}\nENVIRONMENTS = {"production": []}\n',
    )
    with pytest.raises(ConfigurationError, match="must be a mapping"):
        ConfigurationLoader(config_dir, profile="production").load()


def test_loader_wraps_module_import_errors(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    write_module(config_dir, "app.py", "raise RuntimeError('broken config')\n")

    with pytest.raises(ConfigurationError, match="broken config"):
        ConfigurationLoader(config_dir).load()


def test_loader_rejects_invalid_namespace_file_names(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    write_module(config_dir, "bad-name.py", "CONFIG = {}\n")

    with pytest.raises(ConfigurationError, match="valid namespace"):
        ConfigurationLoader(config_dir).load()


def test_loader_cleans_up_imported_modules(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    write_module(config_dir, "app.py", "CONFIG = {}\n")

    ConfigurationLoader(config_dir).load()

    assert not [name for name in sys.modules if name.startswith("_klyro_config_")]


def test_config_security_helpers(tmp_path: Path) -> None:
    config = Config(
        {
            "app": {"name": "Klyro", "debug": False},
            "database": {"password": "do-not-print", "url": "sqlite://"},
        }
    )

    secret = config.get_secret("database.password")
    assert secret is not None
    assert secret.reveal() == "do-not-print"
    assert str(secret) == "**********"
    assert "do-not-print" not in repr(config)
    assert config.redacted()["database"]["password"] == "**********"
    assert config.redacted()["database"]["url"] == "sqlite://"

    assert config.validate({"app.name": str}).get_str("app.name") == "Klyro"
    with pytest.raises(ConfigurationError, match="must be"):
        config.validate({"app.debug": str})
    with pytest.raises(ConfigurationError, match="Expected type"):
        config.validate({"app.name": "not-a-type"})  # type: ignore[dict-item]


def test_config_namespace_errors() -> None:
    config = Config({"app": {"name": "Klyro"}, "scalar": "value"})

    with pytest.raises(ConfigurationError, match="Missing"):
        config.namespace("missing")
    with pytest.raises(ConfigurationError, match="not a mapping"):
        config.namespace("scalar")

from __future__ import annotations

import os
from pathlib import Path

import pytest

from klyro import ConfigurationError, Environment, EnvironmentProfile, Secret


def write_env(path: Path, lines: list[str]) -> None:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_environment_loads_base_and_profile_files(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    write_env(env_file, ["APP_NAME=base", "BASE_ONLY=yes", "APP_DEBUG=false"])
    write_env(tmp_path / ".env.testing", ["APP_NAME=testing", "TEST_ONLY=yes"])

    environment = Environment(env_file=env_file, environ={})

    assert environment.profile is EnvironmentProfile.DEVELOPMENT
    assert environment.get("APP_NAME") == "base"
    assert environment.get("TEST_ONLY") is None
    assert environment.loaded_files == (env_file,)

    testing = Environment(profile="testing", env_file=env_file, environ={})

    assert testing.profile is EnvironmentProfile.TESTING
    assert testing.get("APP_NAME") == "testing"
    assert testing.get("TEST_ONLY") == "yes"
    assert testing.loaded_files == (env_file, tmp_path / ".env.testing")


def test_process_environment_has_highest_precedence(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    write_env(env_file, ["APP_NAME=base"])
    write_env(tmp_path / ".env.production", ["APP_NAME=profile", "APP_DEBUG=false"])

    environment = Environment(
        profile="production",
        env_file=env_file,
        environ={"APP_NAME": "process", "APP_DEBUG": "true"},
    )

    assert environment.get("APP_NAME") == "process"
    assert environment.get_bool("APP_DEBUG") is True
    assert environment.is_production is True


def test_profile_is_selected_from_environment_files(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    write_env(env_file, ["APP_ENV=testing", "APP_NAME=base"])
    write_env(tmp_path / ".env.testing", ["APP_NAME=testing"])

    environment = Environment(env_file=env_file, environ={})

    assert environment.profile is EnvironmentProfile.TESTING
    assert environment.get("APP_NAME") == "testing"


def test_unknown_profile_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="Unknown environment profile"):
        Environment(profile="staging", env_file=tmp_path / ".env", environ={})


def test_typed_accessors_and_required_values(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    write_env(
        env_file,
        [
            "APP_NAME=Klyro",
            "APP_WORKERS=4",
            "APP_RATIO=1.5",
            "APP_DEBUG=on",
            "EMPTY=",
        ],
    )
    environment = Environment(env_file=env_file, environ={})

    assert environment.get_str("APP_NAME") == "Klyro"
    assert environment.get_str("MISSING", "fallback") == "fallback"
    assert environment.get_int("APP_WORKERS") == 4
    assert environment.get_float("APP_RATIO") == 1.5
    assert environment.get_bool("APP_DEBUG") is True
    assert environment.require("APP_NAME") == "Klyro"
    assert environment.has("APP_NAME") is True

    with pytest.raises(ConfigurationError, match="Missing"):
        environment.get_str("MISSING")
    with pytest.raises(ConfigurationError, match="Missing"):
        environment.require("EMPTY")


def test_invalid_typed_values_raise(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    write_env(env_file, ["WORKERS=lots", "RATIO=fast", "DEBUG=maybe"])
    environment = Environment(env_file=env_file, environ={})

    with pytest.raises(ConfigurationError, match="integer"):
        environment.get_int("WORKERS")
    with pytest.raises(ConfigurationError, match="float"):
        environment.get_float("RATIO")
    with pytest.raises(ConfigurationError, match="boolean"):
        environment.get_bool("DEBUG")


def test_secrets_are_masked(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    write_env(env_file, ["API_TOKEN=super-secret", "APP_NAME=Klyro"])
    environment = Environment(env_file=env_file, environ={})

    secret = environment.get_secret("API_TOKEN")
    required = environment.require_secret("API_TOKEN")

    assert isinstance(secret, Secret)
    assert secret.reveal() == "super-secret"
    assert str(secret) == "**********"
    assert "super-secret" not in repr(secret)
    assert required == secret

    redacted = environment.redacted()
    assert redacted["API_TOKEN"] == "**********"
    assert redacted["APP_NAME"] == "Klyro"
    assert "super-secret" not in repr(environment)

    with pytest.raises(ConfigurationError, match="Missing"):
        environment.require_secret("MISSING")


def test_apply_to_environ_is_explicit_and_preserves_process_precedence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env_file = tmp_path / ".env"
    write_env(env_file, ["APP_NAME=from-file", "FILE_ONLY=value"])
    monkeypatch.setenv("APP_NAME", "from-process")
    monkeypatch.delenv("FILE_ONLY", raising=False)
    environment = Environment(env_file=env_file, environ={})

    environment.apply_to_environ()

    assert os.environ["APP_NAME"] == "from-process"
    assert os.environ["FILE_ONLY"] == "value"

    environment.apply_to_environ(override=True)
    assert os.environ["APP_NAME"] == "from-file"


def test_missing_env_file_is_allowed(tmp_path: Path) -> None:
    environment = Environment(env_file=tmp_path / "does-not-exist", environ={})

    assert environment.values == {}
    assert environment.loaded_files == ()


def test_environment_rejects_non_string_variables() -> None:
    with pytest.raises(ConfigurationError, match="strings"):
        Environment(environ={"APP_NAME": 1})  # type: ignore[dict-item]

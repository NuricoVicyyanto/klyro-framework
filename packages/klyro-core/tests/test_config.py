from __future__ import annotations

import pytest

from klyro import Config, ConfigurationError


def test_nested_dotted_lookup_and_defaults() -> None:
    config = Config({"app": {"name": "Klyro", "debug": False}, "server": {"port": 8000}})

    assert config.get("app.name") == "Klyro"
    assert config["server.port"] == 8000
    assert config.get("missing.key", "fallback") == "fallback"
    assert "app.name" in config
    assert "app.missing" not in config
    assert isinstance(config, Config)


def test_typed_getters_and_coercion() -> None:
    config = Config(
        {
            "app": {
                "name": "Klyro",
                "debug": "true",
                "workers": "4",
                "ratio": "1.5",
            }
        }
    )

    assert config.get_str("app.name") == "Klyro"
    assert config.get_bool("app.debug") is True
    assert config.get_int("app.workers") == 4
    assert config.get_float("app.ratio") == 1.5
    assert config.get_bool("app.missing", False) is False
    assert config.get_int("app.missing", 1) == 1


@pytest.mark.parametrize("value", ["yes", "on", "1", "TRUE", 1, True])
def test_boolean_true_values(value: object) -> None:
    assert Config({"flag": value}).get_bool("flag") is True


@pytest.mark.parametrize("value", ["no", "off", "0", "FALSE", 0, False])
def test_boolean_false_values(value: object) -> None:
    assert Config({"flag": value}).get_bool("flag") is False


def test_invalid_typed_values_raise_configuration_error() -> None:
    config = Config({"bad": "maybe", "number": [1], "truth": "sometimes"})

    with pytest.raises(ConfigurationError, match="bool"):
        config.get_bool("truth")
    with pytest.raises(ConfigurationError, match="integer"):
        config.get_int("number")
    with pytest.raises(ConfigurationError, match="string"):
        config.get_str("number")


def test_missing_required_values_raise() -> None:
    config = Config()

    with pytest.raises(ConfigurationError, match="Missing"):
        config.get_str("app.name")
    with pytest.raises(KeyError):
        _ = config["app.name"]


def test_values_are_immutable_copies() -> None:
    source = {"app": {"features": ["routing"]}}
    config = Config(source)

    source["app"]["features"].append("mutated")
    retrieved = config.get("app.features")
    retrieved.append("mutated")

    assert config.get("app.features") == ["routing"]
    exported = config.to_dict()
    exported["app"]["features"].append("mutated")
    assert config.get("app.features") == ["routing"]


def test_merge_is_deep_and_returns_new_config() -> None:
    base = Config({"app": {"name": "Klyro", "debug": False}, "server": {"port": 8000}})

    merged = base.merge({"app": {"debug": True}}, {"server": {"host": "0.0.0.0"}})

    assert merged.get("app.name") == "Klyro"
    assert merged.get_bool("app.debug") is True
    assert merged.get_int("server.port") == 8000
    assert merged.get_str("server.host") == "0.0.0.0"
    assert base.get_bool("app.debug") is False
    assert "server.host" not in base


def test_invalid_configuration_shapes_are_rejected() -> None:
    with pytest.raises(ConfigurationError, match="non-empty"):
        Config({"": 1})
    with pytest.raises(ConfigurationError, match="dots"):
        Config({"app.name": "Klyro"})
    with pytest.raises(ConfigurationError, match="mapping"):
        Config([("app", "Klyro")])  # type: ignore[arg-type]


def test_equality_and_repr() -> None:
    config = Config({"app": {"name": "Klyro"}})

    assert config == Config({"app": {"name": "Klyro"}})
    assert config == {"app": {"name": "Klyro"}}
    assert config != Config()
    assert "Klyro" in repr(config)

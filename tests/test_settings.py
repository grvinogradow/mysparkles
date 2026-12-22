import pytest
import yaml

from settings.settings import Configuration, ConfigurationError, write_terminal


def test_user_configuration_creates_only_missing_files(tmp_path, monkeypatch):
    profile = tmp_path / "profile"

    def config_path(app, author, ensure_exists):
        assert (app, author) == ("mySparkles", "grvinogradow")
        path = profile / author / app
        if ensure_exists:
            path.mkdir(parents=True, exist_ok=True)
        return path

    monkeypatch.setattr("settings.settings.user_config_path", config_path)
    monkeypatch.chdir(tmp_path)
    config = Configuration.for_user()
    assert config.main_path.parent == profile / "grvinogradow" / "mySparkles"
    assert config.load().models == []
    config.models_path.write_text("models: []", encoding="utf-8")
    config.main_path.unlink()
    restored = Configuration.for_user()
    assert restored.main_path.is_file()
    assert restored.models_path.read_text(encoding="utf-8") == "models: []"
    assert list(tmp_path.iterdir()) == [profile]


@pytest.fixture
def config(tmp_path):
    config = Configuration(tmp_path)
    config.main_path.write_text(
        "llama:\n  path: server.exe\n  host: 0.0.0.0\n"
        "  arguments: {-c: 8192, --jinja: true}\n", encoding="utf-8"
    )
    return config


@pytest.fixture
def entry(model):
    return {"name": model.name, "weights": str(model.weights[0])}


def load(config, *entries):
    config.models_path.write_text(yaml.safe_dump({"models": list(entries)}), encoding="utf-8")
    return config.load().models


def test_overrides_are_local_and_preserve_zero(config, entry):
    overrides = {"-c": 0, "--jinja": False, "--port": 8081}
    first, second = load(config, entry | {"arguments": overrides}, entry | {"name": "Second"})
    assert first.command[:3] == ["server.exe", "-m", entry["weights"]]
    assert first.command.count("-c") == 1
    assert first.command[first.command.index("-c") + 1] == "0"
    assert "--jinja" not in first.command
    assert "0.0.0.0" in first.command
    assert "First-model" in first.command
    assert "8192" in second.command
    assert "--jinja" in second.command
    assert "--port" not in second.command


def test_split_weights_require_all_parts(config, entry, tmp_path, caplog):
    part = tmp_path / "second.gguf"
    entry["weights"] = [entry["weights"], str(part)]
    assert load(config, entry) == []
    assert "missing weight files" in caplog.text
    part.touch()
    model, = load(config, entry)
    assert model.weights[1] == part
    assert str(part) not in model.command


def test_legacy_lists_and_custom_alias(config, entry):
    entry.update(arguments=["-a", "custom", "--port", 9000], notes=[{"Size": "3B"}])
    model, = load(config, entry)
    assert model.command[-4:] == ["-a", "custom", "--port", "9000"]
    assert "--alias" not in model.command
    assert model.notes["Size"] == "3B"


def test_bad_yaml_identifies_correct_file(config):
    config.models_path.write_text("models: [", encoding="utf-8")
    with pytest.raises(ConfigurationError) as error:
        config.load()
    assert error.value.path == config.models_path


def test_duplicate_names_rejected(config, entry):
    with pytest.raises(ConfigurationError, match="Duplicate"):
        load(config, entry, entry)


@pytest.mark.parametrize("invalid", [
    {"weights": 1}, {"arguments": "oops"}, {"notes": ["text"]}, {"name": ""}
])
def test_invalid_entries(config, entry, invalid):
    with pytest.raises(ConfigurationError):
        load(config, entry | invalid)


def test_terminal_setting(config, entry):
    config.models_path.write_text(yaml.safe_dump({"models": [entry]}), encoding="utf-8")
    assert config.load().terminal is True

    config.main_path.write_text(
        "llama:\n  path: server.exe\n  terminal: false\n", encoding="utf-8"
    )
    assert config.load().terminal is False

    config.main_path.write_text(
        "llama:\n  path: server.exe\n  terminal: \"false\"\n", encoding="utf-8"
    )
    with pytest.raises(ConfigurationError, match="terminal"):
        config.load()


def test_write_terminal_round_trips_comments(tmp_path):
    path = tmp_path / "settings.yaml"
    path.write_text(
        "# keep me\nllama:\n  path: server.exe\n  terminal: true\n", encoding="utf-8"
    )
    write_terminal(path, False)
    text = path.read_text(encoding="utf-8")
    assert "# keep me" in text
    assert yaml.safe_load(text)["llama"]["terminal"] is False

    write_terminal(path, True)
    assert yaml.safe_load(path.read_text(encoding="utf-8"))["llama"]["terminal"] is True


def test_write_terminal_inserts_missing_key(tmp_path):
    path = tmp_path / "settings.yaml"
    path.write_text("llama:\n  path: server.exe\n", encoding="utf-8")
    write_terminal(path, False)
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert data["llama"]["path"] == "server.exe"
    assert data["llama"]["terminal"] is False

import logging
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

import yaml
from platformdirs import user_config_path
from ruamel.yaml import YAML, YAMLError

from core.instances.model import Model, Arguments, argument_list


logger = logging.getLogger(__name__)
APP_NAME = "mySparkles"
APP_AUTHOR = "grvinogradow"
VERSION = (Path(__file__).resolve().parents[1] / "VERSION").read_text(encoding="ascii").strip()


class ConfigurationError(ValueError):
    def __init__(self, path: Path, message: str):
        self.path = path
        super().__init__(f"{path}: {message}")


@dataclass
class Settings:
    app: dict
    models: list[Model]
    server: Path

    conf_path: Path
    model_conf_path: Path

    terminal: bool = True


class Configuration:
    def __init__(self, path: Path):
        self.main_path = path / "settings.yaml"
        self.models_path = path / "models.yaml"

    @classmethod
    def for_user(cls):
        directory = user_config_path(APP_NAME, APP_AUTHOR, ensure_exists=True)
        config = cls(directory)
        defaults = Path(__file__).resolve().parent / "defaults"
        for path in (config.main_path, config.models_path):
            if not path.exists():
                content = (defaults / path.name).read_bytes()
                with path.open("xb") as file:
                    file.write(content)
                logger.info("Created default configuration: %s", path)
        return config

    def load(self) -> Settings:
        data = self.load_yaml(self.main_path)
        llama = data.get("llama") or {}
        if not isinstance(llama, dict) or not isinstance(llama.get("path"), str) or not llama["path"].strip():
            raise ConfigurationError(self.main_path, "Missing llama.path")
        if "host" in llama and not isinstance(llama["host"], str):
            raise ConfigurationError(self.main_path, "Invalid llama.host")
        terminal = llama.get("terminal", True)
        if not isinstance(terminal, bool):
            raise ConfigurationError(self.main_path, "Invalid llama.terminal")
        self.check_arguments(llama.get("arguments"), self.main_path)

        return Settings(
            app = data.get("app", {}),
            models = self.load_models(llama),
            server = Path(llama["path"]),
            conf_path = self.main_path, model_conf_path = self.models_path,
            terminal = terminal
        )

    def load_yaml(self, path: Path) -> dict:
        logger.debug("Reading configuration from %s", path)
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError) as error:
            raise ConfigurationError(path, str(error)) from error
        if not isinstance(data, dict):
            raise ConfigurationError(path, "Expected a YAML mapping")
        return data

    def check_arguments(self, arguments: Arguments | None, path: Path):
        if arguments is None:
            return
        if isinstance(arguments, dict):
            if all(isinstance(k, str) and k.startswith("-") and
                   not isinstance(v, (list, dict)) for k, v in arguments.items()):
                return
        elif isinstance(arguments, list) and all(isinstance(v, (str, int, float)) for v in arguments):
            return
        raise ConfigurationError(path, "Invalid arguments: expected a mapping or a list")

    def load_arguments(self, defaults: Arguments, arguments: Arguments) -> Arguments:
        if isinstance(defaults, dict) and isinstance(arguments, dict):
            return defaults | arguments

        return argument_list(defaults) + argument_list(arguments)

    def load_models(self, llama: dict) -> list[Model]:
        models = self.load_yaml(self.models_path).get("models")
        if not isinstance(models, list):
            raise ConfigurationError(self.models_path, "Expected a list of models")

        server = Path(llama["path"])
        defaults = llama.get("arguments") or {}
        if llama.get("host"):
            defaults = self.load_arguments({"--host": llama["host"]}, defaults)

        result = []

        names = set()
        for index, model in enumerate(models, 1):
            name = model.get("name") if isinstance(model, dict) else None
            if not isinstance(name, str) or not name.strip():
                raise ConfigurationError(self.models_path, f"Missing name for model {index}")
            if name in names:
                raise ConfigurationError(self.models_path, f"Duplicate model name: {name}")
            names.add(name)

            files = model.get("weights")
            if isinstance(files, str):
                files = [files]
            if not isinstance(files, list) or not files or not all(isinstance(f, str) and f for f in files):
                raise ConfigurationError(self.models_path, f"Invalid weights for {name}")
            weights = list(map(Path, files))

            self.check_arguments(model.get("arguments"), self.models_path)
            notes = model.get("notes") or {}
            if isinstance(notes, list) and all(isinstance(note, dict) for note in notes):
                notes = {k: v for note in notes for k, v in note.items()}
            if not isinstance(notes, dict):
                raise ConfigurationError(self.models_path, f"Invalid notes for {name}")
            if not all(path.is_file() for path in weights):
                logger.warning("Skipping %s: missing weight files", name)
                continue

            result.append(Model(
                name = name,
                weights = weights,
                server = server,
                arguments = self.load_arguments(defaults, model.get("arguments") or {}),
                notes = notes
            ))

        logger.debug("Loaded %d of %d configured models", len(result), len(models))
        return result


def write_terminal(path: Path, enabled: bool):
    editor = YAML()
    editor.preserve_quotes = True
    temporary = None
    try:
        data = editor.load(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("llama"), dict):
            raise ConfigurationError(path, "Expected a llama mapping")
        data["llama"]["terminal"] = enabled
        with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as file:
            temporary = Path(file.name)
            editor.dump(data, file)
        temporary.replace(path)
    except (YAMLError, UnicodeError) as error:
        raise ConfigurationError(path, str(error)) from error
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

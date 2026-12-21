import logging
import os
import subprocess
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from platformdirs import user_log_path

from core.interrupt import interrupt
from core.models import Models
from core.tray import Tray
from core.serve import Server

from settings.settings import APP_AUTHOR, APP_NAME, Configuration, ConfigurationError, Settings


logger = logging.getLogger(__name__)
RESOURCES = Path(__file__).resolve().parent
VERSION = (RESOURCES / "VERSION").read_text(encoding="ascii").strip()


def configure_logging(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        directory / f"{APP_NAME}.log", maxBytes=5 * 1024 * 1024,
        backupCount=5, encoding="utf-8"
    )
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        handlers=[handler],
        force=True,
    )


class Main:
    def __init__(self, settings: Settings):
        self.settings = settings

        self.models = Models(settings.models)
        self.tray = Tray(settings=settings, models=self.models, on_exit=self.stop)
        self.server = Server()

    def start(self):
        try:
            self.tray.start()
        finally:
            logger.debug("Tray closed, stopping all model servers")
            self.models.unload_all()

    def stop(self):
        logger.info("Exit requested")
        self.tray.stop()


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--interrupt":
        try:
            interrupt(int(sys.argv[2]))
        except (OSError, ValueError):
            raise SystemExit(1)
        return

    if sys.argv[1:] == ["--self-test"]:
        Main(Configuration(RESOURCES / "settings" / "defaults").load())
        return

    os.chdir(Path(sys.executable).parent if getattr(sys, "frozen", False) else RESOURCES)
    configure_logging(user_log_path(APP_NAME, APP_AUTHOR))
    logger.info("Starting %s %s", APP_NAME, VERSION)
    try:
        configuration = Configuration.for_user()
        settings = configuration.load()
    except ConfigurationError as error:
        logger.error("Configuration error: %s", error)
        subprocess.Popen(["notepad.exe", error.path.absolute()])
        return

    try:
        Main(settings).start()
    except Exception:
        logger.exception("Application failed")
        raise
    finally:
        logger.info("Application stopped")


if __name__ == "__main__":
    main()

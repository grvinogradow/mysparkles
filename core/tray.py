import logging
import os
import shutil
import subprocess
import sys
import webbrowser
import winreg
from pathlib import Path

import pystray
import easygui
from platformdirs import user_log_path

from pystray import Icon, MenuItem
from PIL import Image

from settings.settings import APP_AUTHOR, APP_NAME, VERSION, ConfigurationError, Settings, write_terminal
from core.instances.model import Model
from core.models import Models


logger = logging.getLogger(__name__)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
REPOSITORY = f"https://github.com/{APP_AUTHOR}/mysparkles"


class Tray:
    def __init__(
        self, settings: Settings, models: Models, on_exit
    ):
        self.settings = settings
        self.models = models
        self.on_exit = on_exit

        with Image.open(Path(__file__).resolve().parents[1] / "assets" / "icon.png") as image:
            icon = image.copy()

        self.app = pystray.Icon(
            name=APP_NAME,
            icon=icon,
            title=APP_NAME,
            menu=self.get_menu()
        )
        self.models.on_exit = self.model_exited

    def model_exited(self, model: Model, code: int):
        self.app.update_menu()
        self.app.notify(f"{model.name} stopped (exit code: {code})")

    def get_menu(self) -> pystray.Menu:

        def toggle_model(model: Model):
            def action(icon: Icon, item: MenuItem):
                try:
                    if self.models.is_loaded(model):
                        self.unload_model(icon, model)
                    else:
                        self.load_model(icon, model)
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
                    logger.exception("Model action failed for %s", model.name)
                    icon.notify(f"{model.name}: {error}")
                finally:
                    icon.update_menu()

            return action

        def open_in_browser(model: Model):
            def action(icon: Icon, item: MenuItem):
                process = self.models.get_process(model)
                if not process:
                    return

                host = process.host
                if host in ("0.0.0.0", "127.0.0.1"):
                    host = "localhost"
                elif host == "::":
                    host = "[::1]"
                elif ":" in host and not host.startswith("["):
                    host = f"[{host}]"

                url = f"http://{host}:{process.port}"
                logger.debug("Opening %s for %s", url, model.name)
                webbrowser.open(url)

            return action

        models = [
            pystray.MenuItem(
                model.name,
                pystray.Menu(
                    pystray.MenuItem(
                        lambda item, model=model: (
                            "Unload" if self.models.is_loaded(model) else "Load"
                        ),
                        toggle_model(model)
                    ),
                    pystray.MenuItem(
                        "Open in browser",
                        open_in_browser(model),
                        visible=lambda item, model=model: self.models.is_loaded(model)
                    ),

                    pystray.Menu.SEPARATOR,

                    *[
                        pystray.MenuItem(
                            f"{name}: {value}",
                            None,
                            enabled = False
                        )
                        for name, value in model.notes.items()
                    ],

                    pystray.MenuItem(
                        "Arguments",
                        pystray.Menu(
                            *[
                                pystray.MenuItem(
                                    argument,
                                    None,
                                    enabled = False
                                )
                                for argument in model.launch_arguments
                            ]
                        ),
                        visible = lambda item, model=model: bool(model.launch_arguments)
                    ),

                    pystray.MenuItem(
                        f"Size: {sum(Path(path).stat().st_size for path in model.weights) / 1024**3:.2f} GiB",
                        None,
                        enabled = False
                    )
                ),
                checked=lambda item, model=model: self.models.is_loaded(model = model),
                radio=True
            )
            for model in self.models.models
        ] if self.models.models else [pystray.MenuItem(
            "No model found",
            None, enabled = False
        )]

        return pystray.Menu(
            pystray.MenuItem(
                APP_NAME,
                pystray.Menu(
                    MenuItem(f"Version: {VERSION}", None, enabled=False),
                    MenuItem(f"Developer: {APP_AUTHOR}", None, enabled=False),
                    MenuItem("Licence: AGPL-3.0", None, enabled=False),
                    pystray.Menu.SEPARATOR,
                    MenuItem("GitHub", lambda icon, item: webbrowser.open(REPOSITORY)),
                    MenuItem("Report an issue", lambda icon, item: webbrowser.open(
                        f"{REPOSITORY}/issues/new"
                    ))
                )
            ),

            pystray.Menu.SEPARATOR,

            *models,

            pystray.Menu.SEPARATOR,

            pystray.MenuItem(
                "Settings",
                pystray.Menu(
                    pystray.MenuItem(
                        "Start at Login",
                        self.toggle_start_at_login,
                        checked=lambda item: self.is_start_at_login()
                    ),
                    pystray.MenuItem(
                        "Show llama terminal",
                        self.toggle_terminal,
                        checked=lambda item: self.models.terminal
                    ),

                    pystray.Menu.SEPARATOR,

                    pystray.MenuItem(
                        "Edit settings.yaml",
                        lambda icon, item: self.open_configuration(self.settings.conf_path.absolute())
                    ),
                    pystray.MenuItem(
                        "Edit models.yaml",
                        lambda icon, item: self.open_configuration(self.settings.model_conf_path.absolute())
                    ),

                    pystray.Menu.SEPARATOR,

                    pystray.MenuItem(
                        "Open logs directory",
                        self.open_logs
                    )
                )
            ),
            pystray.MenuItem("Exit", self.exit)
        )


    def open_configuration(self, path: Path):
        subprocess.Popen(["notepad.exe", path])

    def open_logs(self, icon: Icon, item: MenuItem):
        os.startfile(user_log_path(APP_NAME, APP_AUTHOR))

    def startup_command(self) -> str:
        if getattr(sys, "frozen", False):
            return f'"{sys.executable}"'
        return f'"{sys.executable}" "{Path(__file__).resolve().parents[1] / "main.py"}"'

    def is_start_at_login(self) -> bool:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                value, _ = winreg.QueryValueEx(key, APP_NAME)
        except OSError:
            return False
        return value == self.startup_command()

    def toggle_start_at_login(self, icon: Icon, item: MenuItem):
        command = self.startup_command()
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                current, _ = winreg.QueryValueEx(key, APP_NAME)
            enable = current != command
        except OSError:
            enable = True

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
            ) as key:
                if enable:
                    winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
                else:
                    winreg.DeleteValue(key, APP_NAME)
        except OSError as error:
            logger.exception("Failed to update Start at Login")
            icon.notify(f"Start at Login: {error}")
        finally:
            icon.update_menu()

    def toggle_terminal(self, icon: Icon, item: MenuItem):
        enabled = not self.models.terminal
        try:
            write_terminal(self.settings.conf_path, enabled)
            self.settings.terminal = self.models.terminal = enabled
        except (OSError, ConfigurationError) as error:
            logger.exception("Failed to save the terminal setting")
            icon.notify(f"Show llama terminal: {error}")
        finally:
            icon.update_menu()

    def check_server(self, server: Path) -> bool:
        if server.is_file() or (server.parent == Path(".") and shutil.which(str(server))):
            return True

        path = server.resolve()
        logger.warning("llama-server.exe not found: %s", path)
        if easygui.ynbox(
            f"llama-server.exe was not found at:\n\n{path}\n\n"
            "Extract llama.cpp and its DLLs there, or set llama.path in settings.yaml "
            f"to the full path of llama-server.exe and restart {APP_NAME}.",
            f"{APP_NAME} - Server not found",
            choices=("Open settings.yaml", "Dismiss"),
            default_choice="Open settings.yaml",
            cancel_choice="Dismiss",
        ):
            self.open_configuration(self.settings.conf_path.absolute())
        return False

    def load_model(self, icon: Icon, model: Model):
        if not self.check_server(model.server):
            return
        logger.debug("Load requested for %s", model.name)
        icon.notify(f"Starting {model.name}...")

        self.models.load(model)

    def unload_model(self, icon: Icon, model: Model):
        logger.debug("Unload requested for %s", model.name)
        icon.notify(f"Stopping {model.name}...")

        self.models.unload(model)

    def start(self):
        self.check_server(self.settings.server)
        self.app.run()

    def stop(self):
        self.app.stop()

    def exit(self, icon, item):
        if easygui.ynbox(f"Stop all running models and exit {APP_NAME}?", APP_NAME):
            self.on_exit()

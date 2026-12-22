import logging
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import RLock, Thread

from core.instances.model import Model


logger = logging.getLogger(__name__)


def server_address(command: list[str]) -> tuple[str, int]:
    options = {"--host": "127.0.0.1", "--port": "8080"}
    for index, argument in enumerate(command):
        key, separator, value = argument.partition("=")
        if key in options:
            if not separator:
                if index + 1 == len(command) or command[index + 1].startswith("--"):
                    raise ValueError(f"Missing value for {key}")
                value = command[index + 1]
            options[key] = value

    port = int(options["--port"])
    if not 1 <= port <= 65535:
        raise ValueError(f"Invalid server port: {port}")
    return options["--host"], port


@dataclass
class Process:
    model: Model
    child: subprocess.Popen
    host: str
    port: int
    stopping: bool = False

    @property
    def running(self) -> bool:
        return self.child.poll() is None

    def stop(self, timeout: float) -> None:
        if not self.running:
            return

        try:
            logger.debug("Requesting shutdown of PID %s (timeout: %ss)", self.child.pid, timeout)
            if sys.platform == "win32":
                if getattr(sys, "frozen", False):
                    helper = [sys.executable, "--interrupt"]
                else:
                    # The Windows venv launcher can give its child a new console.
                    python = getattr(sys, "_base_executable", sys.executable)
                    helper = [python, "-I", "-S", str(Path(__file__).with_name("interrupt.py"))]
                try:
                    subprocess.run(
                        [*helper, str(self.child.pid)],
                        creationflags=subprocess.DETACHED_PROCESS,
                        capture_output=True,
                        timeout=3,
                        check=True,
                    )
                except subprocess.CalledProcessError as error:
                    # The server may already be shutting down even if the helper failed.
                    logger.warning(
                        "Ctrl+Break helper for PID %s exited with %s: %s",
                        self.child.pid, error.returncode,
                        (error.stderr or b"").decode(errors="replace").strip(),
                    )
            else:
                self.child.terminate()
            self.child.wait(timeout=timeout)
        except (OSError, subprocess.SubprocessError) as error:
            if self.running:
                logger.warning("Forcing %s to stop: %s", self.model.name, type(error).__name__)
                self.child.kill()
                self.child.wait(timeout=5)


class Models:
    def __init__(self, models: list[Model], terminal: bool = True):
        self.models = models
        self.terminal = terminal
        self.on_exit: Callable[[Model, int], None] | None = None
        self._processes: dict[str, Process] = {}
        self._lock = RLock()

    def get_process(self, model: Model) -> Process | None:
        with self._lock:
            process = self._processes.get(model.name)
            return process if process and process.running else None

    def is_loaded(self, model: Model) -> bool:
        """A live process does not necessarily mean the HTTP server is ready."""
        return self.get_process(model) is not None

    def load(self, model: Model) -> None:
        with self._lock:
            if self.is_loaded(model):
                raise RuntimeError(f"{model.name} is already running")
            for path in model.weights:
                if not path.is_file():
                    raise FileNotFoundError(f"Missing model file: {path}")

            command = model.command
            host, port = server_address(command)
            logger.debug("Launching %s with %d weight file(s) on %s:%s",
                         model.name, len(model.weights), host, port)
            for other in self._processes.values():
                if other.port == port and other.running:
                    raise RuntimeError(f"Port {port} is already used by {other.model.name}")

            flags = 0
            if sys.platform == "win32":
                flags = subprocess.CREATE_NEW_CONSOLE if self.terminal else subprocess.CREATE_NO_WINDOW
            child = subprocess.Popen(command, creationflags=flags)
            process = Process(model, child, host, port)
            self._processes[model.name] = process
            logger.info("Started %s on %s:%s (PID %s)", model.name, host, port, child.pid)
            Thread(target=self._watch, args=(process,), daemon=True).start()

    def _watch(self, process: Process) -> None:
        code = process.child.wait()
        name = process.model.name
        with self._lock:
            # A restart may already have registered a replacement.
            if self._processes.get(name) is not process:
                return
            del self._processes[name]
            if process.stopping:
                return

        logger.warning("%s exited independently (code %s)", name, code)
        if self.on_exit:
            self.on_exit(process.model, code)

    def unload(self, model: Model, timeout: float = 10) -> None:
        with self._lock:
            process = self._processes.get(model.name)
            if process is None:
                return
            process.stopping = True
            try:
                process.stop(timeout)
            finally:
                if process.running:
                    process.stopping = False
                else:
                    logger.info("Stopped %s (exit code %s)", model.name, process.child.returncode)
                    del self._processes[model.name]

    def unload_all(self) -> None:
        with self._lock:
            for process in list(self._processes.values()):
                try:
                    self.unload(process.model)
                except (OSError, subprocess.SubprocessError):
                    logger.exception("Could not stop %s", process.model.name)

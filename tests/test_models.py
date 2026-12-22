import subprocess
import sys
import time
from dataclasses import replace
from threading import Event
from unittest.mock import Mock

import pytest

from core.instances.model import Model
from core.models import Models, Process, server_address


@pytest.mark.parametrize("args, expected", [
    ([], ("127.0.0.1", 8080)),
    (["--host=::1", "--port", "8082"], ("::1", 8082)),
    (["--host", "0.0.0.0", "--port=8081"], ("0.0.0.0", 8081)),
])
def test_address_formats(args, expected):
    assert server_address(["server", *args]) == expected


@pytest.mark.parametrize("port", [0, 65536, -1, "invalid", True])
def test_invalid_port_never_starts_process(manager, model, monkeypatch, port):
    launch = Mock()
    monkeypatch.setattr(subprocess, "Popen", launch)
    model.arguments["--port"] = port
    with pytest.raises(ValueError):
        manager.load(model)
    launch.assert_not_called()


def test_duplicate_and_port_conflict_use_running_address(manager, model, monkeypatch):
    other = replace(model, name="Second", arguments={"--port": 8081})
    launch = Mock()
    launch.return_value.poll.return_value = None
    monkeypatch.setattr("core.models.Thread", Mock())
    monkeypatch.setattr(subprocess, "Popen", launch)
    manager.load(model)
    model.arguments["--port"] = 9000
    with pytest.raises(RuntimeError, match="already running"):
        manager.load(model)
    with pytest.raises(RuntimeError, match="8081"):
        manager.load(other)
    other.arguments["--port"] = 8082
    manager.load(other)
    assert launch.call_count == 2


def test_failed_launch_leaves_no_process(manager, model):
    with pytest.raises(FileNotFoundError):
        manager.load(model)
    assert not manager.is_loaded(model)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows console flags")
def test_terminal_flag_controls_console(model, monkeypatch):
    launch = Mock()
    launch.return_value.poll.return_value = None
    monkeypatch.setattr("core.models.Thread", Mock())
    monkeypatch.setattr(subprocess, "Popen", launch)

    Models([model]).load(model)
    assert launch.call_args.kwargs["creationflags"] == subprocess.CREATE_NEW_CONSOLE

    Models([model], terminal=False).load(model)
    assert launch.call_args.kwargs["creationflags"] == subprocess.CREATE_NO_WINDOW


def test_forced_stop_waits_for_child(model, monkeypatch, caplog):
    child = Mock(pid=123)
    child.poll.return_value = None
    child.wait.side_effect = [subprocess.TimeoutExpired("server", 1), 1]
    monkeypatch.setattr(subprocess, "run", Mock())
    Process(model, child, "localhost", 8081).stop(1)
    child.kill.assert_called_once()
    assert child.wait.call_count == 2
    assert "TimeoutExpired" in caplog.text


def test_unexpected_exit_releases_model_and_notifies(manager, model, monkeypatch):
    exited = Event()
    events = []

    def notify(model, code):
        events.append((model.name, code, manager.is_loaded(model)))
        exited.set()

    manager.on_exit = notify
    monkeypatch.setattr(Model, "command", [sys.executable, "-c", "raise SystemExit(7)"])
    manager.load(model)
    assert exited.wait(5)
    assert events == [(model.name, 7, False)]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows console control events")
@pytest.mark.parametrize("terminal", [True, False])
def test_windows_graceful_shutdown(manager, model, monkeypatch, tmp_path, terminal):
    manager.terminal = terminal
    ready = tmp_path / "ready"
    script = (
        "import signal, sys, time, pathlib\n"
        "signal.signal(signal.SIGBREAK, lambda *_: sys.exit(42))\n"
        "pathlib.Path(sys.argv[1]).touch()\n"
        "while True: time.sleep(0.01)\n"
    )
    python = getattr(sys, "_base_executable", sys.executable)
    monkeypatch.setattr(Model, "command", [python, "-c", script, str(ready)])
    manager.load(model)
    try:
        process = manager.get_process(model)
        deadline = time.monotonic() + 5
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert ready.exists()
    finally:
        manager.unload_all()
    assert process.child.returncode == 42
    assert not manager.is_loaded(model)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows console control events")
def test_helper_failure_preserves_pending_graceful_exit(model, monkeypatch, caplog):
    child = Mock(pid=123)
    child.poll.return_value = None
    child.wait.return_value = 42
    error = subprocess.CalledProcessError(7, "helper", stderr=b"delivery error")
    monkeypatch.setattr(subprocess, "run", Mock(side_effect=error))

    Process(model, child, "localhost", 8081).stop(2)

    child.wait.assert_called_once_with(timeout=2)
    child.kill.assert_not_called()
    assert "exited with 7: delivery error" in caplog.text


def test_inline_alias_is_not_overridden(model):
    model.arguments = ["--alias=custom", "--port=8081"]
    assert "--alias" not in model.command
    assert model.launch_arguments == ["--port=8081"]


@pytest.mark.parametrize("arguments, expected", [
    ({"--n-gpu-layers": -1}, ["--n-gpu-layers -1"]),
    ({"--port": 8081, "--jinja": True}, ["--port 8081", "--jinja"]),
    ({"--port": 8081, "--alias": "custom"}, ["--port 8081"]),
    ({"--jinja": True, "--flash-attn": True}, ["--jinja", "--flash-attn"]),
    ({"--port": 8081, "--ctx-size": 4096, "--no-mmap": False}, ["--port 8081", "--ctx-size 4096"]),
    (["--port", "8081", "--jinja"], ["--port 8081", "--jinja"]),
    ({}, []),
    ([], []),
])
def test_launch_arguments_joins_pairs_and_skips_alias(tmp_path, arguments, expected):
    weights = tmp_path / "model.gguf"
    weights.touch()
    model = Model("First model", [weights], tmp_path / "server.exe", arguments)
    assert model.launch_arguments == expected

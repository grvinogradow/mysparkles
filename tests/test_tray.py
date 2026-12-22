from dataclasses import replace
from unittest.mock import MagicMock, Mock

import pytest
from platformdirs import user_log_path

from core.models import Process
from core.tray import Tray
from main import Main
from settings.settings import APP_AUTHOR, APP_NAME, VERSION


def test_missing_server_offers_settings_and_blocks_launch(manager, model, monkeypatch, tmp_path):
    settings = Mock(server=model.server, conf_path=tmp_path / "settings.yaml")
    warning = Mock(side_effect=[True, False])
    monkeypatch.setattr("core.tray.easygui.ynbox", warning)
    monkeypatch.setattr("core.tray.pystray.Icon", Mock())
    tray = Tray(settings, manager, Mock())
    tray.open_configuration = Mock()
    manager.load = Mock()

    tray.start()
    assert str(model.server.resolve()) in warning.call_args.args[0]
    tray.open_configuration.assert_called_once_with(settings.conf_path)
    tray.app.run.assert_called_once()

    tray.load_model(tray.app, model)
    manager.load.assert_not_called()
    assert warning.call_count == 2
    tray.open_configuration.assert_called_once()

    model.server.touch()
    tray.load_model(tray.app, model)
    manager.load.assert_called_once_with(model)
    assert warning.call_count == 2


@pytest.mark.parametrize("host, url_host", [
    ("0.0.0.0", "localhost"), ("127.0.0.1", "localhost"),
    ("192.168.1.15", "192.168.1.15"), ("::1", "[::1]"), ("::", "[::1]"),
])
def test_browser_tracks_selected_running_model(manager, model, monkeypatch, host, url_host):
    browser = Mock()
    monkeypatch.setattr("core.tray.webbrowser.open", browser)
    monkeypatch.setattr("core.tray.pystray.Icon", Mock())
    manager.models.append(replace(model, name="Second"))
    tray = Tray(Mock(), manager, Mock())
    menu = tray.get_menu()
    for index, selected in enumerate(manager.models):
        items = menu.items[index + 2].submenu.items
        button = next(item for item in items if item.text == "Open in browser")
        assert not button.visible
        child = Mock()
        child.poll.return_value = None
        port = 8081 + index
        manager._processes[selected.name] = Process(selected, child, host, port)
        assert button.visible
        button(tray.app)
        browser.assert_called_once_with(f"http://{url_host}:{port}")
        child.poll.return_value = 1
        assert not button.visible
        browser.reset_mock()
        button(tray.app)
        browser.assert_not_called()


def test_tray_failure_stops_all_servers(monkeypatch):
    monkeypatch.setattr("main.Tray", Mock())
    app = Main(Mock(models=[]))
    app.tray.start.side_effect = RuntimeError("tray stopped")
    app.models.unload_all = Mock()
    with pytest.raises(RuntimeError, match="tray stopped"):
        app.start()
    app.models.unload_all.assert_called_once()


def test_app_menu_and_links(monkeypatch):
    browser = Mock()
    monkeypatch.setattr("core.tray.webbrowser.open", browser)
    monkeypatch.setattr("core.tray.pystray.Icon", Mock())
    tray = Tray(Mock(), Mock(models=[]), Mock())
    title = tray.get_menu().items[0]
    assert title.text == "mySparkles" and title.enabled
    items = title.submenu.items
    assert [item.text for item in items] == [
        f"Version: {VERSION}", "Developer: grvinogradow", "Licence: AGPL-3.0",
        "- - - -", "GitHub", "Report an issue"
    ]
    items[4](tray.app)
    browser.assert_called_once_with("https://github.com/grvinogradow/mysparkles")
    items[5](tray.app)
    browser.assert_called_with("https://github.com/grvinogradow/mysparkles/issues/new")


def test_settings_submenu_names(manager, model, monkeypatch):
    monkeypatch.setattr("core.tray.pystray.Icon", Mock())
    tray = Tray(Mock(), manager, Mock())
    menu = tray.get_menu()

    settings = next(item for item in menu.items if item.text == "Settings")
    assert [item.text for item in settings.submenu.items] == [
        "Start at Login", "Show llama terminal", "- - - -",
        "Edit settings.yaml", "Edit models.yaml", "- - - -", "Open logs directory"
    ]


def test_terminal_toggle_persists_and_updates_menu(manager, monkeypatch, tmp_path):
    monkeypatch.setattr("core.tray.pystray.Icon", Mock())
    conf = tmp_path / "settings.yaml"
    conf.write_text(
        "# keep me\nllama:\n  path: server.exe\n  terminal: true\n", encoding="utf-8"
    )
    tray = Tray(Mock(conf_path=conf), manager, Mock())

    settings = next(item for item in tray.get_menu().items if item.text == "Settings")
    terminal = next(
        item for item in settings.submenu.items if item.text == "Show llama terminal"
    )
    assert terminal.checked is True

    terminal(tray.app)
    assert manager.terminal is False
    text = conf.read_text(encoding="utf-8")
    assert "# keep me" in text
    assert "terminal: false" in text
    tray.app.update_menu.assert_called()

    terminal(tray.app)
    assert manager.terminal is True
    assert "terminal: true" in conf.read_text(encoding="utf-8")


@pytest.mark.parametrize("content", ["llama: [", "llama: false"])
def test_invalid_config_keeps_terminal_state(content, manager, monkeypatch, tmp_path):
    monkeypatch.setattr("core.tray.pystray.Icon", Mock())
    conf = tmp_path / "settings.yaml"
    conf.write_text(content, encoding="utf-8")
    tray = Tray(Mock(conf_path=conf), manager, Mock())
    tray.toggle_terminal(tray.app, Mock())
    assert manager.terminal is True
    assert conf.read_text(encoding="utf-8") == content
    tray.app.notify.assert_called_once()


def test_open_logs_directory(monkeypatch):
    monkeypatch.setattr("core.tray.pystray.Icon", Mock())
    startfile = Mock()
    monkeypatch.setattr("core.tray.os.startfile", startfile)
    tray = Tray(Mock(), Mock(models=[]), Mock())

    settings = next(item for item in tray.get_menu().items if item.text == "Settings")
    logs = next(
        item for item in settings.submenu.items if item.text == "Open logs directory"
    )
    logs(tray.app)
    startfile.assert_called_once_with(user_log_path(APP_NAME, APP_AUTHOR))


def test_start_at_login_toggle(monkeypatch):
    monkeypatch.setattr("core.tray.pystray.Icon", Mock())
    winreg = MagicMock()
    winreg.QueryValueEx.side_effect = FileNotFoundError
    monkeypatch.setattr("core.tray.winreg", winreg)
    tray = Tray(Mock(), Mock(models=[]), Mock())

    settings = next(
        item for item in tray.get_menu().items if item.text == "Settings"
    )
    start = next(
        item for item in settings.submenu.items if item.text == "Start at Login"
    )
    assert start.checked is False

    winreg.QueryValueEx.side_effect = None
    winreg.QueryValueEx.return_value = ("stale value", winreg.REG_SZ)
    start(tray.app)
    winreg.SetValueEx.assert_called_once_with(
        winreg.OpenKey.return_value.__enter__.return_value,
        "mySparkles", 0, winreg.REG_SZ, tray.startup_command()
    )
    tray.app.update_menu.assert_called()

    winreg.QueryValueEx.return_value = (tray.startup_command(), winreg.REG_SZ)
    start(tray.app)
    winreg.DeleteValue.assert_called_once()


def test_arguments_submenu_lists_model_arguments(manager, model, monkeypatch):
    monkeypatch.setattr("core.tray.pystray.Icon", Mock())
    tray = Tray(Mock(), manager, Mock())
    menu = tray.get_menu()

    items = menu.items[2].submenu.items
    arguments = next(item for item in items if item.text == "Arguments")
    assert arguments.visible
    assert [item.text for item in arguments.submenu.items] == ["--port 8081"]
    assert all(not item.enabled for item in arguments.submenu.items)

    manager.models[0] = replace(model, name="No args", arguments={})
    tray = Tray(Mock(), manager, Mock())
    menu = tray.get_menu()
    items = menu.items[2].submenu.items
    assert not next(item for item in items if item.text == "Arguments").visible

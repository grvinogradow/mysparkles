from dataclasses import replace
from unittest.mock import Mock

import pytest

from core.models import Process
from core.tray import Tray
from main import Main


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
        items = menu.items[index].submenu.items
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

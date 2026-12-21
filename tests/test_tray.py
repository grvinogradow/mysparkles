from dataclasses import replace
from unittest.mock import Mock

import pytest

from core.models import Process
from core.tray import Tray
from main import Main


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

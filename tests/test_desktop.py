import pytest

from vexo import desktop
from vexo.apps import App


@pytest.fixture
def calls(monkeypatch):
    log = []
    monkeypatch.setattr(desktop, "_syntax", "lua")
    monkeypatch.setattr(desktop, "_run", lambda argv, **kw: log.append(argv) or "ok")
    return log


def test_workspace_uses_lua_dispatcher(calls):
    desktop.focus_workspace(3)
    assert calls == [["hyprctl", "dispatch", 'hl.dsp.focus({ workspace = "3" })']]


def test_click_offsets_by_monitor_then_clicks(calls, monkeypatch):
    monkeypatch.setattr(desktop, "_monitor", lambda: {"name": "X", "x": 100, "y": 0})
    desktop.click(10, 20)
    assert calls == [
        ["hyprctl", "dispatch", "hl.dsp.cursor.move({ x = 110, y = 20 })"],
        ["ydotool", "click", "0xC0"],
    ]


def test_press_holds_modifiers(calls):
    desktop.press("ctrl+shift+t")
    assert calls == [["wtype", "-M", "ctrl", "-M", "shift", "-k", "t", "-m", "shift", "-m", "ctrl"]]


def test_window_address_cannot_inject_lua(calls):
    with pytest.raises(ValueError):
        desktop.focus_window('0x1" }) os.execute("x')
    assert calls == []


def test_open_app_focuses_when_already_open(monkeypatch):
    focused, launched = [], []
    monkeypatch.setattr(desktop, "list_apps", lambda: [App("Brave", "brave-browser.desktop")])
    monkeypatch.setattr(desktop, "windows", lambda: [{"class": "brave-browser", "address": "0xab"}])
    monkeypatch.setattr(desktop, "focus_window", focused.append)
    monkeypatch.setattr(desktop, "launch_app", launched.append)
    assert desktop.open_app("brave") and focused == ["0xab"] and launched == []
    assert not desktop.open_app("notes for sam")

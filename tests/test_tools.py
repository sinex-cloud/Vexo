from vexo import desktop, tools


def test_list_windows_reads_hyprland_057_data(monkeypatch):
    window = {"address": "0xab", "class": "brave-browser", "title": "Docs",
              "workspace": {"address": "2", "type": "normal", "name": "2"}}
    monkeypatch.setattr(desktop, "windows", lambda: [window])
    assert tools.list_windows() == [
        {"address": "0xab", "app": "brave-browser", "title": "Docs", "workspace": "2"}]


def test_claude_has_window_tools_because_super_shortcuts_fail(monkeypatch):
    done = []
    monkeypatch.setattr(desktop, "focus_workspace", lambda n: done.append(("go", n)))
    monkeypatch.setattr(desktop, "move_to_workspace", lambda n: done.append(("move", n)))
    monkeypatch.setattr(desktop, "close_window", lambda: done.append("close"))
    monkeypatch.setattr(desktop, "fullscreen", lambda: done.append("full"))
    tools.focus_workspace(1)
    tools.move_window_to_workspace(2)
    tools.close_window()
    tools.fullscreen()
    assert done == [("go", 1), ("move", 2), "close", "full"]

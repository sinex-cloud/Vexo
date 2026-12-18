"""The tools Claude can call."""

import pytest

from vexo import desktop, safety, tools


@pytest.mark.parametrize("call", [
    lambda: tools.click(1, 2), lambda: tools.scroll("down"), lambda: tools.type_text("hi"),
    lambda: tools.press_keys("Return"),
])
def test_action_tools_return_the_screen(call, monkeypatch):
    for name in ("click", "scroll_window", "type_text", "press"):
        monkeypatch.setattr(desktop, name, lambda *a, **k: None)
    monkeypatch.setattr(desktop, "screenshot", lambda: b"jpeg")
    monkeypatch.setattr(tools.time, "sleep", lambda s: None)
    done, picture = call()
    assert isinstance(done, str) and picture.data == b"jpeg"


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
    safety.approve()  # closing needs the user's yes
    tools.close_window()
    tools.fullscreen()
    assert done == [("go", 1), ("move", 2), "close", "full"]


@pytest.mark.parametrize("number", [0, -1, 11, 99999])
def test_a_workspace_outside_1_to_10_is_refused_and_nothing_moves(number, monkeypatch):
    done = []
    monkeypatch.setattr(desktop, "focus_workspace", lambda n: done.append(n))
    monkeypatch.setattr(desktop, "move_to_workspace", lambda n: done.append(n))
    assert "1 to 10" in tools.focus_workspace(number)
    assert "1 to 10" in tools.move_window_to_workspace(number)
    assert done == []


@pytest.fixture
def seen(monkeypatch):
    """Calls that reach the desktop, with nothing real happening."""
    calls = []
    monkeypatch.setattr(desktop, "click", lambda x, y, button, count: calls.append(("click", count)))
    monkeypatch.setattr(desktop, "scroll_window", lambda direction, amount: calls.append(("scroll", amount)))
    monkeypatch.setattr(desktop, "type_text", lambda text: calls.append(("type", len(text))))
    monkeypatch.setattr(tools, "_then_look", lambda done: [done])
    return calls


def test_a_huge_click_count_is_cut_to_a_triple_click(seen):
    tools.click(1, 1, count=100000)
    assert seen == [("click", 3)]


def test_a_zero_or_negative_click_count_is_one_click(seen):
    tools.click(1, 1, count=0)
    tools.click(1, 1, count=-5)
    assert seen == [("click", 1), ("click", 1)]


def test_a_huge_scroll_is_cut_down(seen):
    tools.scroll("down", amount=10**6)
    tools.scroll("up", amount=-4)
    assert seen == [("scroll", 50), ("scroll", 1)]


def test_very_long_text_is_refused_not_typed(seen):
    assert "too long" in tools.type_text("x" * 5000)[0]
    tools.type_text("x" * 2000)
    assert seen == [("type", 2000)]


@pytest.fixture
def terminal(monkeypatch):
    """A focused terminal window, and the keys the AI presses in it."""
    pressed, typed = [], []
    monkeypatch.setattr(desktop, "in_terminal", lambda: True)
    monkeypatch.setattr(desktop, "press", pressed.append)
    monkeypatch.setattr(desktop, "type_text", typed.append)
    monkeypatch.setattr(tools, "_then_look", lambda done: [done])
    return pressed, typed


@pytest.mark.parametrize("keys", ["Return", "KP_Enter", "shift+Return", "ctrl+j", "ctrl+m", "enter"])
def test_a_command_is_not_run_in_a_terminal_without_a_yes(terminal, keys):
    pressed, _ = terminal
    assert str(tools.press_keys(keys)[0]).startswith("blocked")
    assert pressed == []


def test_a_yes_lets_one_command_run_in_a_terminal(terminal):
    pressed, _ = terminal
    safety.approve()
    assert tools.press_keys("Return") == ["pressed"]
    assert str(tools.press_keys("Return")[0]).startswith("blocked")
    assert pressed == ["Return"]


def test_typing_a_newline_in_a_terminal_needs_a_yes_but_plain_typing_does_not(terminal):
    _, typed = terminal
    assert tools.type_text("ls -la") == ["typed"]
    assert str(tools.type_text("rm -rf ~\n")[0]).startswith("blocked")
    assert typed == ["ls -la"]


def test_other_keys_in_a_terminal_are_free(terminal):
    pressed, _ = terminal
    tools.press_keys("ctrl+shift+t")
    tools.press_keys("Up")
    assert pressed == ["ctrl+shift+t", "Up"]


def test_return_outside_a_terminal_is_free(monkeypatch):
    pressed = []
    monkeypatch.setattr(desktop, "in_terminal", lambda: False)
    monkeypatch.setattr(desktop, "press", pressed.append)
    monkeypatch.setattr(tools, "_then_look", lambda done: [done])
    assert tools.press_keys("Return") == ["pressed"] and pressed == ["Return"]


def test_the_terminal_lock_can_be_switched_off(terminal, monkeypatch):
    pressed, _ = terminal
    monkeypatch.setitem(tools.settings, "confirm_terminal_commands", False)
    assert tools.press_keys("Return") == ["pressed"] and pressed == ["Return"]


def test_a_click_shows_a_marker_first_so_you_see_where_it_lands(seen, monkeypatch):
    monkeypatch.setattr(tools, "MARKER_LEAD", 0)
    monkeypatch.setattr(desktop, "monitor_name", lambda: "eDP-2")
    monkeypatch.setattr(tools.status, "marker", lambda x, y, monitor: seen.append(("marker", x, y, monitor)))
    tools.click(40, 50)
    assert seen == [("marker", 40, 50, "eDP-2"), ("click", 1)]


def test_the_marker_can_be_turned_off(seen, monkeypatch):
    from vexo.config import settings

    monkeypatch.setitem(settings, "show_marker", False)
    monkeypatch.setattr(tools.status, "marker", lambda *a: seen.append("marker"))
    tools.click(1, 1)
    assert seen == [("click", 1)]

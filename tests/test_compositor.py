"""Choosing the compositor, and what the Sway backend says and does (against canned swaymsg answers)."""

import json

import pytest

from vexo import compositor, process
from vexo.compositor import hyprland, sway
from vexo.config import settings


def test_the_environment_says_which_compositor():
    assert compositor.detect({"HYPRLAND_INSTANCE_SIGNATURE": "x"}, which=lambda t: None) == "hyprland"
    assert compositor.detect({"SWAYSOCK": "/run/sway.sock"}, which=lambda t: None) == "sway"
    assert compositor.detect({"XDG_CURRENT_DESKTOP": "sway"}, which=lambda t: None) == "sway"


def test_without_a_hint_the_installed_tool_decides_and_hyprland_wins_a_tie():
    assert compositor.detect({}, which=lambda t: "/usr/bin/" + t if t == "swaymsg" else None) == "sway"
    assert compositor.detect({}, which=lambda t: "/usr/bin/" + t) == "hyprland"
    assert compositor.detect({}, which=lambda t: None) is None


def test_the_setting_overrides_detection(monkeypatch):
    monkeypatch.setattr(compositor, "_chosen", None)
    monkeypatch.setitem(settings, "compositor", "sway")
    assert compositor.current() is sway
    compositor.reset()
    monkeypatch.setitem(settings, "compositor", "hyprland")
    assert compositor.current() is hyprland


def test_no_compositor_is_a_clear_error_not_a_crash(monkeypatch):
    monkeypatch.setattr(compositor, "_chosen", None)
    monkeypatch.setitem(settings, "compositor", "auto")
    monkeypatch.setattr(compositor, "detect", lambda *a, **k: None)
    with pytest.raises(compositor.NoCompositor, match="Hyprland or Sway"):
        compositor.current()


TREE = {
    "id": 1, "type": "root", "focus": [2], "nodes": [{
        "id": 2, "type": "output", "name": "DP-1", "focus": [4, 3], "nodes": [
            {"id": 3, "type": "workspace", "num": 1, "name": "1", "focus": [11, 10], "nodes": [
                {"id": 10, "type": "con", "pid": 5, "app_id": "firefox", "name": "Docs", "focused": False,
                 "rect": {"x": 0, "y": 20, "width": 800, "height": 580}, "nodes": [], "floating_nodes": []},
                {"id": 11, "type": "con", "pid": 6, "app_id": None, "name": "Old app", "focused": False,
                 "window_properties": {"class": "Steam"}, "rect": {"x": 800, "y": 20, "width": 480, "height": 580},
                 "nodes": [], "floating_nodes": []},
            ], "floating_nodes": []},
            {"id": 4, "type": "workspace", "num": 2, "name": "2: web", "focus": [20], "nodes": [
                {"id": 20, "type": "con", "pid": 7, "app_id": "foot", "name": "term", "focused": True,
                 "rect": {"x": 0, "y": 20, "width": 1280, "height": 700}, "nodes": [], "floating_nodes": []},
            ], "floating_nodes": []},
        ], "floating_nodes": []}],
    "floating_nodes": []}


@pytest.fixture
def swaymsg(monkeypatch):
    """swaymsg answers canned JSON and records every command."""
    sent = []

    def run(argv, binary=False):
        assert argv[0] == "swaymsg"
        sent.append(argv[1:])
        if "-t" in argv:
            kind = argv[argv.index("-t") + 1]
            output = {"name": "DP-1", "active": True, "focused": True, "rect": {"x": 1920, "y": 0, "width": 1280, "height": 720}}
            return json.dumps({"get_tree": TREE, "get_outputs": [output]}[kind])
        return json.dumps([{"success": True}])

    monkeypatch.setattr(process, "run", run)
    return sent


def test_windows_look_the_same_as_hyprland_windows(swaymsg):
    rows = sway.windows()
    assert [w["address"] for w in rows] == ["20", "11", "10"]  # workspace order, then each workspace's focus order
    first = rows[0]
    assert first["class"] == "foot" and first["title"] == "term" and first["workspace"] == {"id": 2, "name": "2: web"}
    assert first["at"] == [0, 20] and first["size"] == [1280, 700]
    assert rows[1]["class"] == "Steam"  # a window from XWayland has no app_id: its class is used


def test_the_most_recently_used_window_ranks_first_within_a_workspace(swaymsg):
    ranks = {w["address"]: w["focusHistoryID"] for w in sway.windows()}
    assert ranks["11"] < ranks["10"]


def test_active_is_the_focused_window(swaymsg):
    assert sway.active()["address"] == "20"


def test_monitor_gives_the_name_and_origin(swaymsg):
    assert sway.monitor() == {"name": "DP-1", "x": 1920, "y": 0}


@pytest.mark.parametrize("call,command", [
    (lambda: sway.focus_workspace(3), "workspace number 3"),
    (lambda: sway.move_to_workspace(4), "move container to workspace number 4"),
    (lambda: sway.close_window(), "kill"),
    (lambda: sway.fullscreen(), "fullscreen toggle"),
    (lambda: sway.focus_direction("l"), "focus left"),
    (lambda: sway.focus_window("11"), "[con_id=11] focus"),
    (lambda: sway.move_cursor_to(10, 20), "seat seat0 cursor set 10 20"),
])
def test_commands_sent_to_sway(call, command, swaymsg):
    call()
    assert swaymsg[-1] == ["-r", command]


def test_a_window_address_cannot_inject_a_command(swaymsg):
    with pytest.raises(ValueError):
        sway.focus_window("1] kill; [con_id=2")
    assert swaymsg == []


def test_a_refused_command_is_an_error_with_swaymsgs_words(monkeypatch):
    monkeypatch.setattr(process, "run", lambda argv, binary=False: json.dumps([{"success": False, "error": "No such workspace"}]))
    with pytest.raises(RuntimeError, match="No such workspace"):
        sway.focus_workspace(9)


def test_the_desktop_facade_uses_the_chosen_compositor(swaymsg, monkeypatch):
    from vexo import desktop

    monkeypatch.setattr(compositor, "_chosen", sway)
    desktop.focus_workspace(2)
    assert desktop.active_class() == "foot"
    desktop.move_cursor(5, 6)  # on the second monitor: its origin is added
    assert swaymsg[-1] == ["-r", "seat seat0 cursor set 1925 6"]


def test_swaymsg_exiting_with_an_error_still_gives_sways_message(monkeypatch):
    """Real swaymsg exits with status 2 and prints the JSON error on stdout."""
    import subprocess

    def refuse(argv, binary=False):
        raise subprocess.CalledProcessError(2, argv, output=json.dumps([{"success": False, "error": "No window matches"}]))

    monkeypatch.setattr(process, "run", refuse)
    with pytest.raises(RuntimeError, match="No window matches"):
        sway.focus_window("5")

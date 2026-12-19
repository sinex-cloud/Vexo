"""Both Hyprland dispatch syntaxes, tested against a fake `hyprctl` program on PATH."""

import json
import stat

import pytest

from vexo import desktop
from vexo.compositor import hyprland


@pytest.fixture
def hyprctl(tmp_path, monkeypatch):
    shim = tmp_path / "hyprctl"
    shim.write_text(SHIM)
    shim.chmod(shim.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    monkeypatch.setenv("SHIM_LOG", str(tmp_path / "log"))
    monkeypatch.setattr(hyprland, "_syntax", None)

    def use(mode):
        monkeypatch.setenv("SHIM_MODE", mode)
        return lambda: [json.loads(line) for line in (tmp_path / "log").read_text().splitlines()]
    return use


SHIM = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["SHIM_LOG"], "a") as f:
    f.write(json.dumps(args) + "\\n")
if args[:2] == ["cursorpos", "-j"]:
    print('{"x": 5, "y": 6}')
elif args[0] == "dispatch":
    lua_form = args[1].startswith("hl.")
    works = lua_form if os.environ["SHIM_MODE"] == "lua" else not lua_form
    print("ok" if works else "Invalid dispatcher")
"""


def test_lua_hyprland_gets_lua_commands(hyprctl):
    seen = hyprctl("lua")
    desktop.focus_workspace(3)
    assert hyprland.syntax() == "lua"
    assert seen()[-1] == ["dispatch", 'hl.dsp.focus({ workspace = "3" })']


def test_old_hyprland_gets_classic_commands(hyprctl):
    seen = hyprctl("legacy")
    desktop.focus_workspace(3)
    desktop.close_window()
    desktop.fullscreen()
    desktop.focus_direction("l")
    desktop.move_to_workspace(2)
    desktop.focus_window("0xab12")
    assert hyprland.syntax() == "legacy"
    assert [c for c in seen() if c[0] == "dispatch"][1:] == [
        ["dispatch", "workspace", "3"], ["dispatch", "killactive"], ["dispatch", "fullscreen", "0"],
        ["dispatch", "movefocus", "l"], ["dispatch", "movetoworkspace", "2"],
        ["dispatch", "focuswindow", "address:0xab12"],
    ]


def test_the_probe_moves_the_cursor_to_where_it_already_is(hyprctl):
    seen = hyprctl("legacy")
    hyprland.syntax()
    assert seen() == [["cursorpos", "-j"], ["dispatch", "hl.dsp.cursor.move({ x = 5, y = 6 })"]]


def test_the_syntax_is_found_only_once(hyprctl):
    seen = hyprctl("lua")
    desktop.focus_workspace(1)
    desktop.focus_workspace(2)
    assert sum(c == ["cursorpos", "-j"] for c in seen()) == 1


def test_legacy_cursor_move(hyprctl, monkeypatch):
    seen = hyprctl("legacy")
    monkeypatch.setattr(hyprland, "monitor", lambda: {"name": "X", "x": 100, "y": 0})
    monkeypatch.setattr(desktop, "_run", lambda argv, **kw: desktop.subprocess.run(argv, capture_output=True, text=True).stdout
                        if argv[0] == "hyprctl" else None)
    desktop.click(10, 20)
    assert ["dispatch", "movecursor", "110", "20"] in seen()


def test_a_dispatcher_hyprland_refuses_is_an_error(hyprctl):
    hyprctl("lua")
    hyprland.syntax()
    with pytest.raises(RuntimeError, match="hyprctl"):
        hyprland.dispatch("not.lua()", "not legacy")


@pytest.mark.parametrize("op,lua,legacy", [
    ("float_on", 'hl.dsp.window.float({ action = "on" })', ["dispatch", "setfloating"]),
    ("next_window", "hl.dsp.window.cycle_next()", ["dispatch", "cyclenext"]),
    ("previous_window", "hl.dsp.window.cycle_next({ next = false })", ["dispatch", "cyclenext", "prev"]),
    ("maximize", 'hl.dsp.window.fullscreen({ mode = "maximized" })', ["dispatch", "fullscreen", "1"]),
])
def test_window_actions_are_sent_in_the_syntax_this_hyprland_takes(hyprctl, op, lua, legacy):
    seen = hyprctl("lua")
    assert desktop.window_op(op) is True and seen()[-1] == ["dispatch", lua]
    hyprland._syntax = None
    seen = hyprctl("legacy")
    assert desktop.window_op(op) is True and seen()[-1] == legacy


def test_an_action_hyprland_does_not_have_is_not_run():
    assert desktop.window_op("shake") is False


def test_lock_prefers_omarchys_lock_then_the_session_lock(monkeypatch):
    started = []
    monkeypatch.setattr(desktop.process, "start", started.append)
    monkeypatch.setattr(desktop.shutil, "which", lambda tool: tool if tool == "omarchy-system-lock" else None)
    assert desktop.lock_screen() is True and started == [["omarchy-system-lock"]]
    started.clear()
    monkeypatch.setattr(desktop.shutil, "which", lambda tool: tool if tool == "loginctl" else None)
    assert desktop.lock_screen() is True and started == [["loginctl", "lock-session"]]
    monkeypatch.setattr(desktop.shutil, "which", lambda tool: None)
    assert desktop.lock_screen() is False


@pytest.mark.parametrize("op,here,goes_to,dispatcher", [
    ("next_workspace", 1, 2, 'hl.dsp.focus({ workspace = "2" })'),
    ("next_workspace", 10, 1, 'hl.dsp.focus({ workspace = "1" })'),  # 10 wraps to 1
    ("previous_workspace", 1, 10, 'hl.dsp.focus({ workspace = "10" })'),
    ("previous_workspace", 5, 4, 'hl.dsp.focus({ workspace = "4" })'),
    ("move_next_workspace", 1, 2, 'hl.dsp.window.move({ workspace = "2" })'),
    ("move_previous_workspace", 1, 10, 'hl.dsp.window.move({ workspace = "10" })'),
])
def test_next_and_previous_workspace_are_the_next_number_even_when_it_is_empty(hyprctl, monkeypatch, op, here, goes_to,
                                                                                  dispatcher):
    seen = hyprctl("lua")
    monkeypatch.setattr(hyprland, "current_workspace", lambda: here)
    assert desktop.window_op(op) is True and seen()[-1] == ["dispatch", dispatcher]

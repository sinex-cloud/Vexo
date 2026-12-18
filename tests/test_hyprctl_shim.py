"""Both Hyprland dispatch syntaxes, tested against a fake `hyprctl` program on PATH."""

import json
import stat

import pytest

from vexo import desktop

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


@pytest.fixture
def hyprctl(tmp_path, monkeypatch):
    shim = tmp_path / "hyprctl"
    shim.write_text(SHIM)
    shim.chmod(shim.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    monkeypatch.setenv("SHIM_LOG", str(tmp_path / "log"))
    monkeypatch.setattr(desktop, "_syntax", None)

    def use(mode):
        monkeypatch.setenv("SHIM_MODE", mode)
        return lambda: [json.loads(line) for line in (tmp_path / "log").read_text().splitlines()]
    return use


def test_lua_hyprland_gets_lua_commands(hyprctl):
    seen = hyprctl("lua")
    desktop.focus_workspace(3)
    assert desktop.syntax() == "lua"
    assert seen()[-1] == ["dispatch", 'hl.dsp.focus({ workspace = "3" })']


def test_old_hyprland_gets_classic_commands(hyprctl):
    seen = hyprctl("legacy")
    desktop.focus_workspace(3)
    desktop.close_window()
    desktop.fullscreen()
    desktop.focus_direction("l")
    desktop.move_to_workspace(2)
    desktop.focus_window("0xab12")
    assert desktop.syntax() == "legacy"
    assert [c for c in seen() if c[0] == "dispatch"][1:] == [
        ["dispatch", "workspace", "3"], ["dispatch", "killactive"], ["dispatch", "fullscreen", "0"],
        ["dispatch", "movefocus", "l"], ["dispatch", "movetoworkspace", "2"],
        ["dispatch", "focuswindow", "address:0xab12"],
    ]


def test_the_probe_moves_the_cursor_to_where_it_already_is(hyprctl):
    seen = hyprctl("legacy")
    desktop.syntax()
    assert seen() == [["cursorpos", "-j"], ["dispatch", "hl.dsp.cursor.move({ x = 5, y = 6 })"]]


def test_the_syntax_is_found_only_once(hyprctl):
    seen = hyprctl("lua")
    desktop.focus_workspace(1)
    desktop.focus_workspace(2)
    assert sum(c == ["cursorpos", "-j"] for c in seen()) == 1


def test_legacy_cursor_move(hyprctl, monkeypatch):
    seen = hyprctl("legacy")
    monkeypatch.setattr(desktop, "_monitor", lambda: {"name": "X", "x": 100, "y": 0})
    monkeypatch.setattr(desktop, "_run", lambda argv, **kw: desktop.subprocess.run(argv, capture_output=True, text=True).stdout
                        if argv[0] == "hyprctl" else None)
    desktop.click(10, 20)
    assert ["dispatch", "movecursor", "110", "20"] in seen()


def test_a_dispatcher_hyprland_refuses_is_an_error(hyprctl):
    hyprctl("lua")
    desktop.syntax()
    with pytest.raises(RuntimeError, match="hyprctl"):
        desktop.dispatch("not.lua()", "not legacy")


def test_default_browser_falls_back_to_xdg_settings(monkeypatch):
    calls = []

    def run(argv, **kw):
        calls.append(argv[0])
        if argv[0] == "omarchy-cmd-default-browser":
            raise desktop.ToolMissing(argv[0])
        return "firefox.desktop\n"
    monkeypatch.setattr(desktop, "_run", run)
    app = desktop._default_app("browser", [desktop.App("Firefox", "firefox.desktop")])
    assert app.desktop_id == "firefox.desktop" and calls == ["omarchy-cmd-default-browser", "xdg-settings"]


def test_default_browser_unknown_everywhere_is_none(monkeypatch):
    def run(argv, **kw):
        raise desktop.ToolMissing(argv[0])
    monkeypatch.setattr(desktop, "_run", run)
    assert desktop._default_app("browser", []) is None

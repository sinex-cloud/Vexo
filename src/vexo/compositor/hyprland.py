"""Hyprland: windows, workspaces, focus and the cursor, through `hyprctl`."""

import json
import re

from vexo import process
from vexo.log import log

name = "Hyprland"
_syntax: str | None = None  # how this Hyprland takes dispatch commands: "lua" or "legacy"; found on first use


def _dispatch(*args: str) -> str:
    return process.run(["hyprctl", "dispatch", *args]).strip()


def syntax() -> str:
    """"lua" for a Hyprland with the Lua config (0.55 and later), "legacy" for the classic dispatchers.

    Found once by sending the cursor to where it already is, which changes nothing either way."""
    global _syntax
    if _syntax is None:
        pos = json.loads(process.run(["hyprctl", "cursorpos", "-j"]))
        probe = f"hl.dsp.cursor.move({{ x = {int(pos['x'])}, y = {int(pos['y'])} }})"
        _syntax = "lua" if _dispatch(probe) == "ok" else "legacy"
        log.debug(f"Hyprland takes {_syntax} dispatch commands")
    return _syntax


def dispatch(lua: str, legacy: str) -> None:
    """Run one Hyprland dispatcher, written in both syntaxes; the one this Hyprland understands is sent."""
    out = _dispatch(lua) if syntax() == "lua" else _dispatch(*legacy.split())
    if out != "ok":
        raise RuntimeError(f"hyprctl: {out}")


def monitor() -> dict:
    """The focused monitor: its name and where its top left corner is in the layout."""
    monitors = json.loads(process.run(["hyprctl", "monitors", "-j"]))
    return next((m for m in monitors if m.get("focused")), monitors[0])


def windows() -> list[dict]:
    """Every window: address, class, title, workspace {id, name}, at [x, y], size [w, h], focusHistoryID (0 = focused)."""
    return json.loads(process.run(["hyprctl", "clients", "-j"]))


def active() -> dict:
    """The focused window, in the same shape as windows() ({} if none)."""
    return json.loads(process.run(["hyprctl", "activewindow", "-j"]))


def focus_window(address: str) -> None:
    if not re.fullmatch(r"0x[0-9a-fA-F]+", address):  # it ends up inside Lua code
        raise ValueError(f"bad window address: {address}")
    dispatch(f'hl.dsp.focus({{ window = "address:{address}" }})', f"focuswindow address:{address}")


def focus_workspace(n: int) -> None:
    dispatch(f'hl.dsp.focus({{ workspace = "{int(n)}" }})', f"workspace {int(n)}")


def move_to_workspace(n: int) -> None:
    dispatch(f'hl.dsp.window.move({{ workspace = "{int(n)}" }})', f"movetoworkspace {int(n)}")


def close_window() -> None:
    dispatch("hl.dsp.window.close()", "killactive")


def fullscreen() -> None:
    dispatch('hl.dsp.window.fullscreen({ mode = "fullscreen" })', "fullscreen 0")


def focus_direction(d: str) -> None:
    dispatch(f'hl.dsp.focus({{ direction = "{d}" }})', f"movefocus {d}")


def move_cursor_to(x: int, y: int) -> None:
    """x, y are layout coordinates (the focused monitor's origin already added)."""
    dispatch(f"hl.dsp.cursor.move({{ x = {x}, y = {y} }})", f"movecursor {x} {y}")


_OPS = {  # a window or workspace action -> (Lua dispatcher, classic dispatcher)
    "float_on": ('hl.dsp.window.float({ action = "on" })', "setfloating"),
    "float_off": ('hl.dsp.window.float({ action = "off" })', "settiled"),
    "float_toggle": ('hl.dsp.window.float({ action = "toggle" })', "togglefloating"),
    "maximize": ('hl.dsp.window.fullscreen({ mode = "maximized" })', "fullscreen 1"),
    "next_window": ("hl.dsp.window.cycle_next()", "cyclenext"),
    "previous_window": ("hl.dsp.window.cycle_next({ next = false })", "cyclenext prev"),
    "next_workspace": ('hl.dsp.focus({ workspace = "m+1" })', "workspace m+1"),
    "previous_workspace": ('hl.dsp.focus({ workspace = "m-1" })', "workspace m-1"),
    "move_next_workspace": ('hl.dsp.window.move({ workspace = "r+1" })', "movetoworkspace r+1"),
    "move_previous_workspace": ('hl.dsp.window.move({ workspace = "r-1" })', "movetoworkspace r-1"),
}


def window_op(op: str) -> bool:
    """Runs one of the actions above. False if this compositor does not have it."""
    if op not in _OPS:
        return False
    dispatch(*_OPS[op])
    return True

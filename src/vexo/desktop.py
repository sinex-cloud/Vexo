"""Every call that looks at or controls the desktop."""

import json
import re
import subprocess
import sys
import time
from pathlib import Path

from vexo.apps import App, launch_app, list_apps, match_app
from vexo.config import settings
from vexo.errors import ToolMissing
from vexo.log import log

ICON = Path(__file__).parent / "assets" / "vexo.svg"
_BUTTONS = {"left": "0xC0", "right": "0xC1", "middle": "0xC2"}
_MODIFIERS = {"ctrl": "ctrl", "shift": "shift", "alt": "alt", "super": "logo", "logo": "logo"}
# Commands that name the default app for each spoken kind; the first one that answers wins.
_DEFAULT_APPS = {
    "browser": [["omarchy-cmd-default-browser"], ["xdg-settings", "get", "default-web-browser"]],
    "terminal": [["xdg-terminal-exec", "--print-id"]],
    "files": [["xdg-mime", "query", "default", "inode/directory"]],
}
_syntax: str | None = None  # how this Hyprland takes dispatch commands: "lua" or "legacy"; found on first use


def _run(argv: list[str], binary: bool = False):
    try:
        return subprocess.run(argv, check=True, capture_output=True, text=not binary, timeout=15).stdout
    except FileNotFoundError:
        raise ToolMissing(argv[0]) from None


def _dispatch(*args: str) -> str:
    return _run(["hyprctl", "dispatch", *args]).strip()


def syntax() -> str:
    """"lua" for a Hyprland with the Lua config (0.55 and later), "legacy" for the classic dispatchers.

    Found once by sending the cursor to where it already is, which changes nothing either way."""
    global _syntax
    if _syntax is None:
        pos = json.loads(_run(["hyprctl", "cursorpos", "-j"]))
        probe = f"hl.dsp.cursor.move({{ x = {int(pos['x'])}, y = {int(pos['y'])} }})"
        _syntax = "lua" if _dispatch(probe) == "ok" else "legacy"
        log.debug(f"Hyprland takes {_syntax} dispatch commands")
    return _syntax


def dispatch(lua: str, legacy: str) -> None:
    """Run one Hyprland dispatcher, written in both syntaxes; the one this Hyprland understands is sent."""
    out = _dispatch(lua) if syntax() == "lua" else _dispatch(*legacy.split())
    if out != "ok":
        raise RuntimeError(f"hyprctl: {out}")


def _monitor() -> dict:
    monitors = json.loads(_run(["hyprctl", "monitors", "-j"]))
    return next((m for m in monitors if m.get("focused")), monitors[0])


WORKSPACES = 10  # Omarchy binds 1 to 10; a typo must not create workspace 99999


def focus_workspace(n: int) -> None:
    dispatch(f'hl.dsp.focus({{ workspace = "{int(n)}" }})', f"workspace {int(n)}")


def move_to_workspace(n: int) -> None:
    dispatch(f'hl.dsp.window.move({{ workspace = "{int(n)}" }})', f"movetoworkspace {int(n)}")


def close_window() -> None:
    dispatch("hl.dsp.window.close()", "killactive")


def fullscreen() -> None:
    dispatch('hl.dsp.window.fullscreen({ mode = "fullscreen" })', "fullscreen 0")


def focus_direction(d: str) -> None:
    if d not in ("l", "r", "u", "d"):
        raise ValueError(f"bad direction: {d}")
    dispatch(f'hl.dsp.focus({{ direction = "{d}" }})', f"movefocus {d}")


def windows() -> list[dict]:
    return json.loads(_run(["hyprctl", "clients", "-j"]))


def active_class() -> str:
    """The app class of the focused window ("" if none)."""
    return json.loads(_run(["hyprctl", "activewindow", "-j"])).get("class", "")


def active_address() -> str:
    """The address of the focused window ("" if none or unknown)."""
    try:
        return json.loads(_run(["hyprctl", "activewindow", "-j"])).get("address", "")
    except Exception:  # noqa: BLE001 - this only narrows a safety check, it must never break the caller
        return ""


def focus_window(address: str) -> None:
    if not re.fullmatch(r"0x[0-9a-fA-F]+", address):  # it ends up inside Lua code
        raise ValueError(f"bad window address: {address}")
    dispatch(f'hl.dsp.focus({{ window = "address:{address}" }})', f"focuswindow address:{address}")


def move_cursor(x: int, y: int) -> None:
    """x, y are screenshot coordinates on the focused monitor."""
    m = _monitor()
    _cursor(int(x) + m["x"], int(y) + m["y"])


def _cursor(x: int, y: int) -> None:
    dispatch(f"hl.dsp.cursor.move({{ x = {x}, y = {y} }})", f"movecursor {x} {y}")


def click(x: int, y: int, button: str = "left", count: int = 1) -> None:
    code = _BUTTONS[button]
    move_cursor(x, y)
    repeat = ["--repeat", str(int(count))] if count > 1 else []
    _run(["ydotool", "click", *repeat, code])


def scroll(direction: str, amount: int = 5) -> None:
    dx, dy = {"up": (0, 1), "down": (0, -1), "left": (-1, 0), "right": (1, 0)}[direction]
    _run(["ydotool", "mousemove", "--wheel", "-x", str(dx * int(amount)), "-y", str(dy * int(amount))])


def scroll_window(direction: str, amount: int = 5) -> None:
    """Scroll the focused window, wherever the mouse was left."""
    w = json.loads(_run(["hyprctl", "activewindow", "-j"]))
    if w.get("at"):
        cx, cy = (p + s // 2 for p, s in zip(w["at"], w["size"], strict=True))
        _cursor(cx, cy)
    scroll(direction, amount)


def press(keys: str) -> None:
    """A key or chord such as "Return" or "ctrl+shift+t"."""
    *mods, key = keys.split("+")
    held = [_MODIFIERS[m.lower()] for m in mods]
    argv = ["wtype"]
    for m in held:
        argv += ["-M", m]
    argv += ["-k", key]
    for m in reversed(held):
        argv += ["-m", m]
    _run(argv)


def type_text(text: str) -> None:
    _run(["wtype", "--", text])


def volume(change: str) -> None:
    sink = "@DEFAULT_AUDIO_SINK@"
    if change == "toggle":
        _run(["wpctl", "set-mute", sink, "toggle"])
    else:
        _run(["wpctl", "set-volume", "-l", "1.0", sink, change])


def media_pause() -> None:
    press("XF86AudioPlay")


def note(message: str) -> None:
    """Show a line in a terminal, but not as a popup: for what the bar already shows."""
    if sys.stderr.isatty():
        print(f"vexo: {message}", file=sys.stderr)


def notify(message: str) -> None:
    # a question stays visible for as long as it can be answered
    ms = int(settings["ask_window"] * 1000) if "?" in message else 2500
    if sys.stderr.isatty():  # show it in a terminal, but keep speech out of the service log
        print(f"vexo: {message}", file=sys.stderr)
    try:
        _run(["notify-send", "-a", "Vexo", "-i", str(ICON), "-t", str(ms),
              "-h", "string:x-canonical-private-synchronous:vexo", "--", "Vexo", message])
    except (OSError, subprocess.SubprocessError) as e:
        log.warning(f"popup failed: {e}")


def screenshot() -> bytes:
    """JPEG of the focused monitor; one pixel is one screen coordinate."""
    return _run(["grim", "-s", "1", "-o", _monitor()["name"], "-t", "jpeg", "-q", "70", "-"], binary=True)


def look() -> tuple[bytes, str]:
    """What a model needs to start acting at once: a screenshot and the open windows, as text."""
    rows = []
    for w in sorted(windows(), key=lambda w: w.get("focusHistoryID", 99))[:25]:
        focused = " [focused]" if w.get("focusHistoryID") == 0 else ""
        rows.append(f"- {w.get('class', '?')}: {str(w.get('title', ''))[:80]} "
                    f"(workspace {w.get('workspace', {}).get('id', '?')}, address {w.get('address', '?')}){focused}")
    return screenshot(), "\n".join(rows) or "(no windows)"


def _default_app(kind: str, apps: list[App]) -> App | None:
    desktop_id = ""
    for command in _DEFAULT_APPS[kind]:
        try:
            desktop_id = _run(command).strip()
        except (OSError, subprocess.SubprocessError):
            continue
        if desktop_id:
            break
    desktop_id = desktop_id.split(":")[0]  # xdg-terminal-exec may add an action
    return next((a for a in apps if a.desktop_id == desktop_id),
                App(kind, desktop_id) if desktop_id else None)


def _find_app(name: str) -> App | None:
    apps = list_apps()
    key = name.strip().lower()
    return _default_app(key, apps) if key in _DEFAULT_APPS else match_app(key, apps, cutoff=0.8)


def _windows_of(app: App) -> list[dict]:
    ids = {app.desktop_id.removesuffix(".desktop").lower(), app.name.lower()}
    return [w for w in windows() if w.get("class", "").lower() in ids]


def open_app(name: str) -> bool:
    """Focus the app if it has a window, else launch it. False if unknown."""
    app = _find_app(name)
    if app is None:
        return False
    if mine := _windows_of(app):
        focus_window(mine[0]["address"])
    else:
        launch_app(app)
    return True


def focus_app(window_class: str) -> bool:
    """Focus the most recently used window of this app class (as Hyprland names it). False if it has none."""
    mine = [w for w in windows() if w.get("class", "").lower() == window_class.lower()]
    if not mine:
        return False
    focus_window(min(mine, key=lambda w: w.get("focusHistoryID", 99))["address"])
    return True


def close_app(name: str) -> bool:
    """Close the app's most recently used window. False if unknown or not open."""
    app = _find_app(name)
    mine = _windows_of(app) if app else []
    if not mine:
        return False
    focus_window(min(mine, key=lambda w: w.get("focusHistoryID", 99))["address"])
    close_window()
    return True


def search(text: str, new_tab: bool = False) -> None:
    """Search the web from a browser's address bar."""
    press("ctrl+t" if new_tab else "ctrl+l")
    time.sleep(0.2)  # let the tab open
    type_text(text)
    press("Return")

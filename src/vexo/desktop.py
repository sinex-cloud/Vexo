"""Every call that looks at or controls the desktop."""

import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from vexo import compositor, process
from vexo.apps import App, launch_app, list_apps, match_app
from vexo.config import settings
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


_KIND_ALIASES = {  # other ways of saying the same kind of app
    "file manager": "files", "file explorer": "files", "files app": "files", "folders": "files",
    "web browser": "browser", "internet": "browser", "command line": "terminal", "console": "terminal",
}


def _run(argv: list[str], binary: bool = False):
    return process.run(argv, binary=binary)


WORKSPACES = 10  # Omarchy binds 1 to 10; a typo must not create workspace 99999


def focus_workspace(n: int) -> None:
    compositor.current().focus_workspace(int(n))


def move_to_workspace(n: int) -> None:
    compositor.current().move_to_workspace(int(n))


def close_window() -> None:
    compositor.current().close_window()


def fullscreen() -> None:
    compositor.current().fullscreen()


_STEPS = {"next_workspace": (1, False), "previous_workspace": (-1, False),
          "move_next_workspace": (1, True), "move_previous_workspace": (-1, True)}


def window_op(op: str) -> bool:
    """A window or workspace action by name (float_on, maximize, next_window, next_workspace, ...). False if the
    compositor has no such action, so the caller can leave it to the AI.

    "Next workspace" is the next number, empty or not, and 10 wraps to 1. The compositors' own "next" skips empty
    workspaces, which does nothing when you only use workspace 1."""
    if op in _STEPS:
        step, move = _STEPS[op]
        n = (compositor.current().current_workspace() - 1 + step) % WORKSPACES + 1
        (move_to_workspace if move else focus_workspace)(n)
        return True
    return compositor.current().window_op(op)


def lock_screen() -> bool:
    """Lock the screen with Omarchy's lock when it is there, else the session's own. False if neither exists."""
    for argv in (["omarchy-system-lock"], ["loginctl", "lock-session"]):
        if shutil.which(argv[0]):
            process.start(argv)
            return True
    return False


def focus_direction(d: str) -> None:
    if d not in ("l", "r", "u", "d"):
        raise ValueError(f"bad direction: {d}")
    compositor.current().focus_direction(d)


def windows() -> list[dict]:
    """Every window: address, class, title, workspace {id, name}, at [x, y], size [w, h], focusHistoryID (0 = focused)."""
    return compositor.current().windows()


def active_class() -> str:
    """The app class of the focused window ("" if none)."""
    return compositor.current().active().get("class", "")


def active_address() -> str:
    """The address of the focused window ("" if none or unknown)."""
    try:
        return compositor.current().active().get("address", "")
    except Exception:  # noqa: BLE001 - this only narrows a safety check, it must never break the caller
        return ""


def active_text() -> str:
    """The app class and title of the focused window, for matching against what a question named ("" if unknown)."""
    try:
        window = compositor.current().active()
        return f"{window.get('class', '')} {window.get('title', '')}".strip()
    except Exception:  # noqa: BLE001 - this only widens a safety check by a match, it must never break the caller
        return ""


_TERMINALS = {
    "foot", "footclient", "kitty", "alacritty", "ghostty", "com.mitchellh.ghostty", "wezterm", "org.wezfurlong.wezterm",
    "xterm", "urxvt", "st", "gnome-terminal-server", "org.gnome.terminal", "konsole", "org.kde.konsole", "terminator",
    "tilix", "xfce4-terminal", "ptyxis", "org.gnome.ptyxis", "blackbox", "rio", "contour", "lxterminal", "sakura",
}


def in_terminal() -> bool:
    """Is the focused window a terminal? False when unknown."""
    try:
        return compositor.current().active().get("class", "").lower() in _TERMINALS
    except Exception:  # noqa: BLE001 - this only narrows a safety check, it must never break the caller
        return False


def focus_window(address: str) -> None:
    compositor.current().focus_window(address)


def move_cursor(x: int, y: int) -> None:
    """x, y are screenshot coordinates on the focused monitor."""
    m = compositor.current().monitor()
    compositor.current().move_cursor_to(int(x) + m["x"], int(y) + m["y"])


def monitor_name() -> str:
    """The focused monitor's name ("" if unknown)."""
    try:
        return compositor.current().monitor().get("name", "")
    except Exception:  # noqa: BLE001 - the marker is decoration, it must never break a click
        return ""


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
    w = compositor.current().active()
    if w.get("at"):
        cx, cy = (p + s // 2 for p, s in zip(w["at"], w["size"], strict=True))
        compositor.current().move_cursor_to(cx, cy)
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


_CLIPBOARD = {
    "copy": "ctrl+c", "paste": "ctrl+v", "cut": "ctrl+x", "undo": "ctrl+z", "redo": "ctrl+shift+z", "select_all": "ctrl+a",
}
# in a terminal ctrl+c and ctrl+z would stop the running program
_TERMINAL_CLIPBOARD = {"copy": "ctrl+shift+c", "paste": "ctrl+shift+v"}


def clipboard(kind: str) -> bool:
    """Copy, paste, cut, undo, redo or select all in the focused window.

    False when the focused terminal has no safe key for it."""
    keys = (_TERMINAL_CLIPBOARD if in_terminal() else _CLIPBOARD).get(kind)
    if keys is None:
        return False
    press(keys)
    return True


def brightness(change: str) -> None:
    """Change the screen brightness, for example "10%+"; never all the way to black."""
    _run(["brightnessctl", "--min-value=1", "set", change])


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
    return _run(["grim", "-s", "1", "-o", compositor.current().monitor()["name"], "-t", "jpeg", "-q", "70", "-"], binary=True)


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
    key = _KIND_ALIASES.get(key, key)
    return _default_app(key, apps) if key in _DEFAULT_APPS else match_app(key, apps, cutoff=0.8)


BROWSER_CLASSES = ("chrom", "brave", "firefox", "zen", "vivaldi", "librewolf", "opera", "edge", "helium")
_KIND_CLASSES = {  # window classes that belong to a kind of app: a site opened as an app has a class of its own
    "browser": BROWSER_CLASSES,
    "terminal": ("alacritty", "kitty", "foot", "ghostty", "wezterm", "xterm", "konsole", "terminal", "terminator", "ptyxis"),
    "files": ("nautilus", "thunar", "dolphin", "nemo", "pcmanfm", "folio"),
}


def _windows_of(app: App) -> list[dict]:
    ids = {app.desktop_id.removesuffix(".desktop").lower(), app.name.lower()}
    return [w for w in windows() if w.get("class", "").lower() in ids]


def _windows_for(name: str, app: App | None) -> list[dict]:
    """The open windows of what you named, most recently used first: by the app's own class, else by the kind of app
    ("the browser" also means a site opened as an app), else by the name inside the class. Never by title: closing
    "google docs" must not close a whole browser window because one tab has that title."""
    key = _KIND_ALIASES.get(name.strip().lower(), name.strip().lower())
    found = _windows_of(app) if app else []
    if not found and key in _KIND_CLASSES:
        found = [w for w in windows() if any(c in w.get("class", "").lower() for c in _KIND_CLASSES[key])]
    squeezed = re.sub(r"\W", "", key)
    if not found and len(squeezed) >= 3:
        found = [w for w in windows() if squeezed in re.sub(r"\W", "", w.get("class", "").lower())]
    return sorted(found, key=lambda w: w.get("focusHistoryID", 99))


def open_app(name: str) -> bool:
    """Focus the app if it has a window, else launch it. False if unknown."""
    app = _find_app(name)
    if app is None:
        return False
    if mine := _windows_for(name, app):
        focus_window(mine[0]["address"])
    else:
        launch_app(app)
    return True


def switch_to_app(name: str) -> bool:
    """Focus the app's most recently used window. False if the app is unknown or has no window (it is not launched)."""
    mine = _windows_for(name, _find_app(name))
    if not mine:
        return False
    focus_window(mine[0]["address"])
    return True


def close_app(name: str) -> bool:
    """Close the app's most recently used window. False if unknown or not open."""
    mine = _windows_for(name, _find_app(name))
    if not mine:
        return False
    focus_window(mine[0]["address"])
    close_window()
    return True


def knows_app(name: str) -> bool:
    """True if `name` is an installed app (or a kind of app, like "browser") that open_app can find."""
    return _find_app(name) is not None


def search(text: str, new_tab: bool = False) -> None:
    """Search the web from a browser's address bar."""
    press("ctrl+t" if new_tab else "ctrl+l")
    time.sleep(0.2)  # let the tab open
    type_text(text)
    press("Return")

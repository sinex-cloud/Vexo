"""The only things Claude can do: see the screen and control it. No shell, no files."""

import time

from mcp.server.mcpserver import Image, MCPServer

from vexo import desktop, safety, status
from vexo.config import settings

server = MCPServer("vexo")
MARKER_LEAD = 0.25  # seconds the cursor arrow glides in before the real pointer clicks
SETTLE = 0.4  # seconds for the screen to react before it is photographed
MAX_CLICKS, MAX_SCROLL, MAX_TEXT = 3, 50, 2000  # limits, so one bad call cannot flood the desktop


def _runs_a_command(keys: str) -> bool:
    """Keys that submit a line: Return, Enter, ctrl+j and ctrl+m."""
    *mods, key = keys.lower().replace(" ", "").split("+")
    return key in {"return", "enter", "kp_enter"} or (key in {"j", "m"} and "ctrl" in mods)


def _command_needs_a_yes(what: str) -> list | None:
    """In a terminal the AI may type, but running what it typed needs your yes (unless you turned the lock off)."""
    if not (settings["confirm_terminal_commands"] and desktop.in_terminal()):
        return None
    if not safety.consume(window=desktop.active_address(), about=desktop.active_text()):
        return [safety.blocked(what)]
    return None


def _then_look(done: str) -> list:
    """Every action answers with the screen after it, so Claude sees what happened."""
    time.sleep(SETTLE)
    return [done, Image(data=desktop.screenshot(), format="jpeg")]


@server.tool()
def screenshot() -> Image:
    """See the focused monitor. Image pixels are the coordinates to use with click."""
    return Image(data=desktop.screenshot(), format="jpeg")


@server.tool()
def click(x: int, y: int, button: str = "left", count: int = 1) -> list:
    """Click at screenshot coordinates. button: left, right or middle. count 2 double-clicks.
    Returns the screen afterwards."""
    if settings["show_marker"]:
        status.marker(x, y, desktop.monitor_name())
        time.sleep(MARKER_LEAD)
    desktop.click(x, y, button, min(max(count, 1), MAX_CLICKS))
    return _then_look("clicked")


@server.tool()
def scroll(direction: str, amount: int = 5) -> list:
    """Scroll the focused window: up, down, left or right. Returns the screen afterwards."""
    desktop.scroll_window(direction, min(max(amount, 1), MAX_SCROLL))
    return _then_look("scrolled")


@server.tool()
def type_text(text: str) -> list:
    """Type text where the cursor is (up to 2000 characters). Returns the screen afterwards."""
    if len(text) > MAX_TEXT:
        return [f"text too long: type at most {MAX_TEXT} characters at a time"]
    if "\n" in text and (stopped := _command_needs_a_yes("running a command in the terminal")):
        return stopped
    desktop.type_text(text)
    return _then_look("typed")


@server.tool()
def press_keys(keys: str) -> list:
    """Press a key or app shortcut, for example Return, ctrl+l, ctrl+shift+t. Returns the screen afterwards.
    Desktop (super) shortcuts do not work: use the window and workspace tools.
    Shortcuts that close or delete need the user's yes first, and so does Return in a terminal."""
    if safety.risky_keys(keys) and not safety.consume(window=desktop.active_address(), about=desktop.active_text()):
        return [safety.blocked(f"pressing {keys}")]
    if _runs_a_command(keys) and (stopped := _command_needs_a_yes("running a command in the terminal")):
        return stopped
    desktop.press(keys)
    return _then_look("pressed")


@server.tool()
def list_windows() -> list[dict]:
    """Open windows with their address, app, title and workspace."""
    return [{"address": w["address"], "app": w["class"], "title": w["title"],
             "workspace": w["workspace"]["name"]} for w in desktop.windows()]


@server.tool()
def focus_window(address: str) -> str:
    """Bring a window to the front, using its address from list_windows."""
    desktop.focus_window(address)
    return "focused"


@server.tool()
def focus_workspace(number: int) -> str:
    """Switch to a workspace (1 to 10)."""
    if not 1 <= number <= desktop.WORKSPACES:
        return f"Workspaces are 1 to {desktop.WORKSPACES}."
    desktop.focus_workspace(number)
    return "switched"


@server.tool()
def move_window_to_workspace(number: int) -> str:
    """Move the focused window to a workspace (1 to 10)."""
    if not 1 <= number <= desktop.WORKSPACES:
        return f"Workspaces are 1 to {desktop.WORKSPACES}."
    desktop.move_to_workspace(number)
    return "moved"


@server.tool()
def close_window() -> str:
    """Close the focused window. Needs the user's yes first."""
    if not safety.consume(window=desktop.active_address(), about=desktop.active_text()):
        return safety.blocked("closing the window")
    desktop.close_window()
    return "closed"


@server.tool()
def fullscreen() -> str:
    """Toggle fullscreen for the focused window."""
    desktop.fullscreen()
    return "toggled"


@server.tool()
def open_app(name: str) -> str:
    """Open an installed app by name, or focus it if already open."""
    return "opened" if desktop.open_app(name) else f"no app called {name}"


if __name__ == "__main__":
    server.run()

"""The only things Claude can do: see the screen and control it. No shell, no files."""

from mcp.server.mcpserver import Image, MCPServer

from vexo import desktop

server = MCPServer("vexo")


@server.tool()
def screenshot() -> Image:
    """See the focused monitor. Image pixels are the coordinates to use with click."""
    return Image(data=desktop.screenshot(), format="jpeg")


@server.tool()
def click(x: int, y: int, button: str = "left", count: int = 1) -> str:
    """Click at screenshot coordinates. button: left, right or middle. count 2 double-clicks."""
    desktop.click(x, y, button, count)
    return "clicked"


@server.tool()
def scroll(direction: str, amount: int = 5) -> str:
    """Scroll the focused window: up, down, left or right."""
    desktop.scroll_window(direction, amount)
    return "scrolled"


@server.tool()
def type_text(text: str) -> str:
    """Type text where the cursor is."""
    desktop.type_text(text)
    return "typed"


@server.tool()
def press_keys(keys: str) -> str:
    """Press a key or app shortcut, for example Return, ctrl+l, ctrl+shift+t.
    Desktop (super) shortcuts do not work: use the window and workspace tools."""
    desktop.press(keys)
    return "pressed"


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
    """Switch to a workspace."""
    desktop.focus_workspace(number)
    return "switched"


@server.tool()
def move_window_to_workspace(number: int) -> str:
    """Move the focused window to a workspace."""
    desktop.move_to_workspace(number)
    return "moved"


@server.tool()
def close_window() -> str:
    """Close the focused window. Ask first if work may be unsaved."""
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

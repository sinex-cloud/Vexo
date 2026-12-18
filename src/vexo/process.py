"""Running the small programs Vexo drives (hyprctl, swaymsg, grim, wtype, ydotool ...)."""

import subprocess

from vexo.errors import ToolMissing


def run(argv: list[str], binary: bool = False):
    """Runs a program and returns what it printed. A missing program is a ToolMissing with the fix in the message."""
    try:
        return subprocess.run(argv, check=True, capture_output=True, text=not binary, timeout=15).stdout
    except FileNotFoundError:
        raise ToolMissing(argv[0]) from None


def start(argv: list[str]) -> None:
    """Starts a program and does not wait for it. No shell is used. A missing program is a ToolMissing."""
    try:
        subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        raise ToolMissing(argv[0]) from None

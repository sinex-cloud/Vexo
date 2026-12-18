"""Runs saved steps straight on the desktop. No AI, no tokens."""

import time
from collections.abc import Callable

from vexo import desktop

SETTLE = 0.4  # seconds between steps, for the screen to react
APP_START = 1.2  # an app needs longer before the next step reaches it


def _workspace(a: dict) -> int:
    number = int(a["number"])
    if not 1 <= number <= desktop.WORKSPACES:
        raise RuntimeError(f"workspace {number} does not exist")
    return number


def _focus_app(a: dict) -> None:
    if not desktop.focus_app(a["app"]):
        raise RuntimeError(f"no {a['app']} window")


def _steps() -> dict[str, Callable]:
    return {
        "focus_app": _focus_app,
        "open_app": lambda a: desktop.open_app(a["name"]),
        "focus_workspace": lambda a: desktop.focus_workspace(_workspace(a)),
        "move_window_to_workspace": lambda a: desktop.move_to_workspace(_workspace(a)),
        "fullscreen": lambda a: desktop.fullscreen(),
        "press_keys": lambda a: desktop.press(a["keys"]),
        "type_text": lambda a: desktop.type_text(a["text"]),
        "scroll": lambda a: desktop.scroll_window(a["direction"], int(a.get("amount", 5))),
    }


def run(steps: list[dict], keep_going: Callable[[], bool] = lambda: True, sleep=time.sleep) -> None:
    """Does each step in order. Stops quietly when `keep_going()` turns false (you said stop).
    A step that fails raises, so the caller can hand the task to the AI instead."""
    table = _steps()
    for step in steps:
        if not keep_going():
            return
        done = table[step["tool"]](step["args"])
        if step["tool"] == "open_app" and done is False:  # desktop.open_app says False when it finds no such app
            raise RuntimeError(f"no app called {step['args'].get('name')}")
        sleep(APP_START if step["tool"] == "open_app" else SETTLE)

"""A lock in code on actions that cannot be undone: the AI may only take them after you said yes to its question.

The Daemon records your yes here; the tools (a separate process for Claude) read it from a file in the runtime directory."""

import json
import os
import re
import time
from pathlib import Path

APPROVAL_SECONDS = 60  # a yes is good for one risky action, for this long
_YES = re.compile(r"^\W*(yes|yeah|yep|yup|sure|ok|okay|go ahead|do it|confirm|confirmed|proceed|please do|correct)\b", re.I)
_RISKY_WORDS = re.compile(
    r"\b(close|closing|delete|deleting|remove|removing|quit|exit|kill|erase|discard|terminate|shut|run|running|execute|executing|command)\b",
    re.I)
_DELETE_KEYS = {"delete", "kp_delete"}


def approval_file() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return Path(runtime) / "vexo" / "approval.json"


def is_yes(text: str) -> bool:
    """Does this answer start with a clear yes? "yes, close it" is one; "no, don't" and "maybe" are not."""
    return bool(_YES.match(text.strip()))


def question_unlocks(question: str) -> bool:
    """Did the AI's question name an action the lock covers? Only then does a yes unlock it: a yes to "Shall I continue?"
    must not become permission to close a window a moment later."""
    return bool(_RISKY_WORDS.search(question))


def approve(clock=time.time, window: str = "") -> None:
    """Records your yes. `window` is the focused window's address then: the yes is for that window only."""
    path = approval_file()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(json.dumps({"until": clock() + APPROVAL_SECONDS, "window": window}))


def revoke() -> None:
    approval_file().unlink(missing_ok=True)


def consume(clock=time.time, window: str = "") -> bool:
    """Uses up the yes, if there is a fresh one. Returns whether the action may go ahead.

    `window` is the window focused now. A yes given while another window was focused is not good for this one
    (focus follows the mouse, so it can move in the seconds between your yes and the action)."""
    path = approval_file()
    try:
        saved = json.loads(path.read_text())
        until, given_for = saved["until"], saved.get("window", "")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    path.unlink(missing_ok=True)
    return clock() <= until and (not given_for or not window or given_for == window)


def risky_keys(keys: str) -> bool:
    """Shortcuts that close or delete things, whatever the order of the modifiers: ctrl+w and ctrl+q (with any extra
    modifier), alt+F4, and Delete with or without modifiers."""
    *mods, key = keys.lower().replace(" ", "").split("+")
    return key in _DELETE_KEYS or (key in {"w", "q"} and "ctrl" in mods) or (key == "f4" and "alt" in mods)


def blocked(action: str) -> str:
    """What the AI is told when it tries a risky action without a yes."""
    return (f"blocked: {action} needs the user's yes first, given while that same window is focused. Ask one yes/no "
            "question that ends in '?', naming the app and the window title and saying plainly what you will do "
            "(close, delete or run), and stop. Only after they say yes, try again.")

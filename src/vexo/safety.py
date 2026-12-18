"""A lock in code on actions that cannot be undone: the AI may only take them after you said yes to its question.

The Daemon records your yes here; the tools (a separate process for Claude) read it from a file in the runtime directory."""

import json
import os
import re
import time
from pathlib import Path

APPROVAL_SECONDS = 60  # a yes is good for one risky action, for this long
_YES = re.compile(
    r"^\W*(yes|yeah|yep|yup|sure|ok|okay|go ahead|do it|confirm|confirmed|proceed|please do|correct|affirmative"
    r"|absolutely|definitely|of course|go for it|(close|delete|remove|run|do) (it|that|this))\b", re.I)
_RISKY_WORDS = re.compile(
    r"\b(close|closing|delete|deleting|remove|removing|quit|exit|kill|erase|discard|terminate|shut|run|running|execute|executing|command)\b",
    re.I)
_DELETE_KEYS = {"delete", "kp_delete"}
_FILLER = {"the", "this", "that", "window", "windows", "close", "closing", "delete", "deleting", "remove", "removing",
           "run", "running", "command", "and", "app", "application", "tab", "your", "have", "with", "for", "you"}


def _words(text: str) -> set[str]:
    """The words that can name something: three letters or more, and not one of the words every question has."""
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 3 and w not in _FILLER}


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


def approve(clock=time.time, window: str = "", question: str = "") -> None:
    """Records your yes. It is good for the window focused now and for any window the AI's `question` named."""
    path = approval_file()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(json.dumps({"until": clock() + APPROVAL_SECONDS, "window": window, "question": question}))


def revoke() -> None:
    approval_file().unlink(missing_ok=True)


def consume(clock=time.time, window: str = "", about: str = "") -> bool:
    """Uses up the yes, if there is a fresh one. Returns whether the action may go ahead.

    `window` is the window focused now and `about` its app class and title. The yes covers the window that was focused
    when you said it, and any window the AI's question named: focus follows the mouse, so the AI often focuses the
    window it asked about after you answered."""
    path = approval_file()
    try:
        saved = json.loads(path.read_text())
        until, given_for, asked = saved["until"], saved.get("window", ""), saved.get("question", "")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    path.unlink(missing_ok=True)
    named = bool(_words(asked) & _words(about))
    return clock() <= until and (not given_for or not window or given_for == window or named)


def risky_keys(keys: str) -> bool:
    """Shortcuts that close or delete things, whatever the order of the modifiers: ctrl+w and ctrl+q (with any extra
    modifier), alt+F4, and Delete with or without modifiers."""
    *mods, key = keys.lower().replace(" ", "").split("+")
    return key in _DELETE_KEYS or (key in {"w", "q"} and "ctrl" in mods) or (key == "f4" and "alt" in mods)


def blocked(action: str) -> str:
    """What the AI is told when it tries a risky action without a yes."""
    return (f"blocked: {action} needs the user's yes first, to a question that names that window. Ask one yes/no "
            "question that ends in '?', naming the app and the window title and saying plainly what you will do "
            "(close, delete or run), and stop. Only after they say yes, try again.")

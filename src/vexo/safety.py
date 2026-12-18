"""A lock in code on actions that cannot be undone: the AI may only take them after you said yes to its question.

The Daemon records your yes here; the tools (a separate process for Claude) read it from a file in the runtime directory."""

import json
import os
import re
import time
from pathlib import Path

APPROVAL_SECONDS = 60  # a yes is good for one risky action, for this long
_YES = re.compile(r"^\W*(yes|yeah|yep|yup|sure|ok|okay|go ahead|do it|confirm|confirmed|proceed|please do|correct)\b", re.I)
_CLOSING_KEYS = {"ctrl+w", "ctrl+q", "alt+f4", "ctrl+shift+w", "ctrl+shift+q", "delete", "shift+delete"}


def approval_file() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return Path(runtime) / "vexo" / "approval.json"


def is_yes(text: str) -> bool:
    """Does this answer start with a clear yes? "yes, close it" is one; "no, don't" and "maybe" are not."""
    return bool(_YES.match(text.strip()))


def approve(clock=time.time) -> None:
    path = approval_file()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(json.dumps({"until": clock() + APPROVAL_SECONDS}))


def revoke() -> None:
    approval_file().unlink(missing_ok=True)


def consume(clock=time.time) -> bool:
    """Uses up the yes, if there is a fresh one. Returns whether the action may go ahead."""
    path = approval_file()
    try:
        until = json.loads(path.read_text())["until"]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    path.unlink(missing_ok=True)
    return clock() <= until


def risky_keys(keys: str) -> bool:
    """Shortcuts that close or delete things."""
    return keys.lower().replace(" ", "") in _CLOSING_KEYS


def blocked(action: str) -> str:
    """What the AI is told when it tries a risky action without a yes."""
    return (f"blocked: {action} needs the user's yes first. Ask one yes/no question that ends in '?' and stop. "
            "Only after they say yes, try again.")

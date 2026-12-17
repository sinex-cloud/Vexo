"""What Vexo is doing, written where the bar widget can read it."""

import json
import os
import time
from pathlib import Path


def state_file() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return Path(runtime) / "vexo" / "state.json"


def write(mode: str, left: float = 0) -> None:
    """mode: starting, sleeping, listening, working, asking or muted. left: seconds it stays awake."""
    path = state_file()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"mode": mode, "until": time.time() + left}))
    tmp.replace(path)  # the widget never reads half a file


def clear() -> None:
    """Vexo is not running: the widget hides itself."""
    try:
        state_file().unlink(missing_ok=True)
    except OSError:
        pass


def publish(mode: str, left: float = 0) -> None:
    """write, but a full disk or odd runtime directory must never stop the assistant."""
    try:
        write(mode, left)
    except OSError:
        pass

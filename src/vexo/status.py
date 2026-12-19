"""What Vexo is doing, written where the screen overlay can read it."""

import json
import math
import os
import threading
import time
from pathlib import Path

from vexo.config import settings

_lock = threading.RLock()  # reentrant: the stop signal can arrive while the main thread is writing
_state = {"mode": "off", "until": 0.0, "span": 0.0, "level": 0.0, "text": "", "text_until": 0.0, "step": "",
          "by": "", "text_by": ""}
_AWAKE = ("listening", "asking")


def overlay_installed() -> bool:
    """Is the V overlay plugin set up? Without it, replies are shown as desktop popups instead."""
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return any((config / "omarchy" / "plugins").glob("*vexo*"))


def state_file() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return Path(runtime) / "vexo" / "state.json"


def marker_file() -> Path:
    return state_file().with_name("marker.json")


def marker(x: int, y: int, monitor: str, at: float | None = None) -> None:
    """Where the AI is about to click, in screenshot coordinates on `monitor`: the overlay draws a cursor there.
    This runs inside the click, so any failure is dropped."""
    try:
        path = marker_file()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"x": int(x), "y": int(y), "monitor": monitor, "at": time.time() if at is None else at}))
        tmp.replace(path)
    except (OSError, ValueError):
        pass


def _flush() -> None:
    path = state_file()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(_state))
    tmp.replace(path)  # the overlay never reads half a file


def write(mode: str, left: float = 0, by: str = "") -> None:
    """mode: starting, sleeping, listening, working, asking or muted. left: seconds it stays awake.
    by: who is working, shown while the mode is working ("Claude")."""
    with _lock:
        if mode == "starting" and not marker_file().exists():
            _safely(marker, 0, 0, "", 0.0)  # the overlay watches this file, so it has to exist
        _state.update(mode=mode, until=time.time() + left, span=settings["window"] if left else 0.0)
        if mode not in _AWAKE:
            _state["level"] = 0.0
        if mode != "working":
            _state["step"] = ""
        _state["by"] = by if mode == "working" else ""
        if mode == "working":  # new work: the last reply is old news, and must not read as this task's "Done"
            _state.update(text="", text_until=0.0, text_by="")
        _flush()


def level(value: float) -> None:
    """How loud you are right now, 0 to 1. Only shown while awake."""
    with _lock:
        _state["level"] = round(value, 2) if _state["mode"] in _AWAKE else 0.0
        _flush()


def step(text: str) -> None:
    """What Claude is doing right now, shown while it works."""
    with _lock:
        _state["step"] = text
        _flush()


def say(text: str, seconds: float, by: str = "") -> None:
    """A reply or an error the overlay shows for a while. by: who said it ("Vexo" for a command it ran itself)."""
    with _lock:
        _state.update(text=text, text_until=time.time() + seconds, text_by=by)
        _flush()


def working_by() -> str:
    """Who is working right now ("Claude"), or "" when nothing is."""
    with _lock:
        return _state["by"] if _state["mode"] == "working" else ""


def loudness(frame) -> float:
    """One audio frame (int16) as 0 (silence, -50 dB) to 1 (loud speech, -22 dB)."""
    rms = math.sqrt(sum(float(x) ** 2 for x in frame[::8]) / max(1, len(frame[::8]))) / 32768
    return min(1.0, max(0.0, (20 * math.log10(rms + 1e-9) + 50) / 28))


def pid_file() -> Path:
    return state_file().with_name("pid")


def clear() -> None:
    """Vexo is not running: the widget hides itself."""
    with _lock:
        _state.update(mode="off", until=0.0, span=0.0, level=0.0, text="", text_until=0.0, step="", by="", text_by="")
    try:
        state_file().unlink(missing_ok=True)
    except OSError:
        pass


def publish(mode: str, left: float = 0, by: str = "") -> None:
    """write, but a full disk or odd runtime directory must never stop the assistant."""
    _safely(write, mode, left, by)


def _safely(call, *args) -> None:
    try:
        call(*args)
    except OSError:
        pass

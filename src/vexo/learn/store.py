"""Routines on disk, and the rule for which steps may be saved.

Only steps that do the same thing every time are saved: opening an app, switching workspace, keys, fixed text, scrolling.
Clicks (screen positions), window addresses and anything irreversible are not."""

import json
import re
import time
from difflib import SequenceMatcher
from pathlib import Path

from vexo import safety
from vexo.config import DATA_DIR

ROUTINES_FILE = DATA_DIR / "routines.json"
REPLAYABLE = {
    "open_app", "focus_app", "focus_workspace", "move_window_to_workspace", "fullscreen", "press_keys", "type_text", "scroll",
}
LOOKING = {"screenshot", "list_windows"}  # only for the AI's eyes: nothing to replay
_UNSTABLE = {
    "click": "clicks", "focus_window": "switching to a window by its address", "close_window": "closing windows",
    "close": "closing windows", "close_app": "closing apps",
}
_FAST_LANE = {  # a fast command -> the tool step that does the same thing
    "workspace": ("focus_workspace", lambda a: {"number": int(a)}),
    "move": ("move_window_to_workspace", lambda a: {"number": int(a)}),
    "fullscreen": ("fullscreen", lambda a: {}),
    "press": ("press_keys", lambda a: {"keys": a}),
    "browser": ("press_keys", lambda a: {"keys": a}),
    "scroll": ("scroll", lambda a: {"direction": a}),
    "type": ("type_text", lambda a: {"text": a}),
    "open": ("open_app", lambda a: {"name": a}),
}
SIMILAR = 0.9  # how alike two sentences must be, for a phrase of two words or more


def normalize(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


def with_app_names(steps: list[dict], windows: list[dict]) -> list[dict]:
    """A step that focuses a window by address becomes one that focuses the app: the address is gone next time.
    An address that no window has stays as it is, and steps_to_save then says it cannot be remembered."""
    app_of = {w["address"]: w["class"] for w in windows if w.get("address") and w.get("class")}
    return [{"tool": "focus_app", "args": {"app": app_of[s["args"]["address"]]}}
            if s["tool"] == "focus_window" and s["args"].get("address") in app_of else s for s in steps]


def action_steps(action) -> list[dict]:
    """The steps a fast command did, so "remember all of this" can include it. A command with no equivalent keeps its
    own name, and steps_to_save then says it cannot be remembered."""
    if action.name in _FAST_LANE:
        tool, make = _FAST_LANE[action.name]
        return [{"tool": tool, "args": make(action.arg)}]
    return [{"tool": action.name, "args": {}}]


def steps_to_save(steps: list[dict]) -> tuple[list[dict], str]:
    """The steps worth replaying, and "" when all is well or a sentence saying what cannot be remembered."""
    kept = []
    for step in steps:
        tool = step["tool"]
        if tool in LOOKING:
            continue
        if tool == "press_keys" and safety.risky_keys(str(step["args"].get("keys", ""))):
            return [], "I cannot remember keys that close or delete things."
        if tool in _UNSTABLE:
            return [], f"I cannot remember {_UNSTABLE[tool]} yet."
        if tool not in REPLAYABLE:
            return [], f"I cannot remember the step {tool}."
        kept.append({"tool": tool, "args": step["args"]})
    return kept, "" if kept else "That did not do anything I can remember."


class Routines:
    def __init__(self, path: Path | None = None):
        self.path = path or ROUTINES_FILE

    def _load(self) -> list[dict]:
        try:
            data = json.loads(self.path.read_text())["routines"]
            return [r for r in data if isinstance(r, dict) and r.get("steps") and r.get("phrases")]
        except (OSError, ValueError, KeyError, TypeError):
            return []  # no file or a damaged one: no routines, never a crash

    def all(self) -> list[dict]:
        return self._load()

    def add(self, name: str, phrases: list[str], steps: list[dict]) -> None:
        keep = [r for r in self._load() if normalize(r["name"]) != normalize(name)]  # saving again replaces
        keep.append({"name": name, "phrases": [normalize(p) for p in [name, *phrases] if normalize(p)], "steps": steps,
                     "saved": time.strftime("%Y-%m-%d %H:%M:%S")})
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"routines": keep}, indent=1))
        tmp.replace(self.path)

    def forget(self, name: str) -> bool:
        before = self._load()
        keep = [r for r in before if normalize(r["name"]) != normalize(name)]
        if len(keep) == len(before):
            return False
        self.path.write_text(json.dumps({"routines": keep}, indent=1))
        return True

    def find(self, text: str) -> list[dict] | None:
        """The steps of the routine this sentence asks for, or None."""
        said = normalize(text)
        if not said:
            return None
        for routine in self._load():
            for phrase in routine["phrases"]:
                if said == phrase or (len(phrase.split()) >= 2 and SequenceMatcher(None, said, phrase).ratio() >= SIMILAR):
                    return routine["steps"]
        return None

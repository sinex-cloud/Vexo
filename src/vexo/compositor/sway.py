"""Sway: windows, workspaces, focus and the cursor, through `swaymsg`.

Sway names a window by a number (its con_id) where Hyprland uses an address; windows() reports it as a string in the
same shape Hyprland uses, so the rest of Vexo does not care which compositor it is on."""

import json
import re
import subprocess

from vexo import process

name = "Sway"
_LEAF = ("con", "floating_con")


def _ask(kind: str):
    return json.loads(process.run(["swaymsg", "-r", "-t", kind]))


def _command(text: str) -> None:
    """Runs one sway command; raises with sway's own message if it was refused."""
    try:
        answer = process.run(["swaymsg", "-r", text])
    except subprocess.CalledProcessError as e:  # swaymsg exits with 2 when sway refuses the command
        answer = e.stdout or "[]"
        if not json.loads(answer):
            raise RuntimeError(f"swaymsg: {e}") from e
    for result in json.loads(answer):
        if not result.get("success"):
            raise RuntimeError(f"swaymsg: {result.get('error', 'failed')}")


def _walk(node: dict, workspace: dict | None, found: list) -> None:
    """Collects the windows, following each container's focus order so the most recent comes first."""
    if node.get("type") == "workspace":
        workspace = node
    kids = node.get("nodes", []) + node.get("floating_nodes", [])
    if not kids and node.get("type") in _LEAF and node.get("pid"):
        found.append((node, workspace or {}))
        return
    by_id = {k["id"]: k for k in kids}
    first = [by_id[i] for i in node.get("focus", []) if i in by_id]
    for kid in first + [k for k in kids if k not in first]:
        _walk(kid, workspace, found)


def windows() -> list[dict]:
    found: list = []
    _walk(_ask("get_tree"), None, found)
    rows = []
    for rank, (w, ws) in enumerate(found):
        rect = w.get("rect", {})
        rows.append({
            "address": str(w["id"]),
            "class": w.get("app_id") or (w.get("window_properties") or {}).get("class") or "",
            "title": w.get("name") or "",
            "workspace": {"id": ws.get("num", -1), "name": ws.get("name", "")},
            "at": [rect.get("x", 0), rect.get("y", 0)], "size": [rect.get("width", 0), rect.get("height", 0)],
            "focusHistoryID": rank, "focused": bool(w.get("focused")),
        })
    return rows


def active() -> dict:
    """The focused window, in the same shape as windows() ({} if none)."""
    return next((w for w in windows() if w["focused"]), {})


def monitor() -> dict:
    outputs = [o for o in _ask("get_outputs") if o.get("active", True)]
    chosen = next((o for o in outputs if o.get("focused")), outputs[0])
    return {"name": chosen["name"], "x": chosen["rect"]["x"], "y": chosen["rect"]["y"]}


def focus_window(address: str) -> None:
    if not re.fullmatch(r"\d+", address):
        raise ValueError(f"bad window address: {address}")
    _command(f"[con_id={address}] focus")


def focus_workspace(n: int) -> None:
    _command(f"workspace number {int(n)}")


def move_to_workspace(n: int) -> None:
    _command(f"move container to workspace number {int(n)}")


def close_window() -> None:
    _command("kill")


def fullscreen() -> None:
    _command("fullscreen toggle")


def focus_direction(d: str) -> None:
    _command(f"focus {({'l': 'left', 'r': 'right', 'u': 'up', 'd': 'down'})[d]}")


def move_cursor_to(x: int, y: int) -> None:
    _command(f"seat seat0 cursor set {int(x)} {int(y)}")


_OPS = {  # a window or workspace action -> the sway command (no "maximize": sway has none)
    "float_on": "floating enable", "float_off": "floating disable", "float_toggle": "floating toggle",
    "next_window": "focus next", "previous_window": "focus prev",
    "next_workspace": "workspace next_on_output", "previous_workspace": "workspace prev_on_output",
    "move_next_workspace": "move container to workspace next_on_output",
    "move_previous_workspace": "move container to workspace prev_on_output",
}


def window_op(op: str) -> bool:
    """Runs one of the actions above. False if this compositor does not have it."""
    if op not in _OPS:
        return False
    _command(_OPS[op])
    return True

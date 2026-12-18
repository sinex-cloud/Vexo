"""The part of the desktop that depends on the compositor: windows, workspaces, focus, the cursor's place.

Each backend is a module with the same functions (see hyprland.py). `current()` picks the one this session runs on.
Everything else Vexo does (screenshots, mouse and keys, opening apps, notifications) works on any Wayland desktop."""

import os
import shutil
from types import ModuleType

from vexo.config import settings

BACKENDS = ("hyprland", "sway")


class NoCompositor(RuntimeError):
    """No supported compositor was found, so window and workspace commands are off."""

    def __init__(self):
        super().__init__("No supported compositor found (Hyprland or Sway): window and workspace control is off. "
                         "Clicks, typing and opening apps still work.")


_chosen: ModuleType | None = None


def detect(env=os.environ, which=shutil.which) -> str | None:
    """Which compositor this session runs on, from the environment first, then from the tools that are installed."""
    if env.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    if env.get("SWAYSOCK"):
        return "sway"
    desktop = env.get("XDG_CURRENT_DESKTOP", "").lower()
    for name in BACKENDS:
        if name in desktop:
            return name
    return next((name for name, tool in (("hyprland", "hyprctl"), ("sway", "swaymsg")) if which(tool)), None)


def current() -> ModuleType:
    """The backend module for this session. Raises NoCompositor if there is none."""
    global _chosen
    if _chosen is None:
        from vexo.compositor import hyprland, sway

        wanted = settings["compositor"]
        name = detect() if wanted == "auto" else wanted
        _chosen = {"hyprland": hyprland, "sway": sway}.get(name)
    if _chosen is None:
        raise NoCompositor
    return _chosen


def reset() -> None:
    """Forget the choice (tests, or a config change)."""
    global _chosen
    _chosen = None

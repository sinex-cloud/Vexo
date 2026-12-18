"""`vexo install-overlay`: puts the V overlay into Omarchy's plugin folder.

The plugin is copied, not linked, so it also works when Vexo was installed as a tool and its folder moves on upgrade."""

import json
import os
import shutil
import subprocess
from pathlib import Path

PLUGIN_ID = "sinex-cloud.vexo-overlay"
SOURCE = Path(__file__).parent / "overlay"
AFTER = [["omarchy-shell", "shell", "rescanPlugins"], ["omarchy", "plugin", "enable", PLUGIN_ID], ["omarchy-restart-shell"]]


def target() -> Path:
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return config / "omarchy" / "plugins" / PLUGIN_ID


def _ours(path: Path) -> bool:
    try:
        return json.loads((path / "manifest.json").read_text()).get("id") == PLUGIN_ID
    except (OSError, ValueError):
        return False


def install(now: bool = False, force: bool = False, run=subprocess.run) -> str:
    """Copies the plugin. With now=True it also enables it and restarts the Omarchy shell (the bar blinks once)."""
    dest = target()
    if not dest.parent.parent.exists():
        raise RuntimeError("Omarchy was not found (no ~/.config/omarchy). The overlay needs Omarchy; "
                           "without it replies show as popups.")
    if dest.exists() or dest.is_symlink():
        if not (force or (dest.is_dir() and not dest.is_symlink() and _ours(dest))):
            raise RuntimeError(f"{dest} already exists and is not a copy Vexo made. Use --force to replace it")
        shutil.rmtree(dest) if dest.is_dir() and not dest.is_symlink() else dest.unlink()
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SOURCE, dest)
    if not now:
        return "Copied the overlay to " + str(dest) + ". Run: " + " && ".join(" ".join(c) for c in AFTER)
    for command in AFTER:
        run(command, check=True, capture_output=True, timeout=30)
    return f"Installed the overlay to {dest} and restarted the Omarchy shell."


def uninstall(now: bool = False, run=subprocess.run) -> str:
    dest = target()
    if not _ours(dest) or dest.is_symlink():
        return "No overlay copy made by Vexo was found."
    shutil.rmtree(dest)
    if now:
        run(["omarchy-restart-shell"], check=True, capture_output=True, timeout=30)
    return "Removed the overlay." + ("" if now else " Run omarchy-restart-shell to update the bar.")

"""`vexo install-service`: run Vexo as a systemd user service that starts at login.

The unit points at the Python that is running this command, so it works from any folder or install method."""

import subprocess
import sys

from vexo.config import CONFIG_FILE

MARK = "# Written by 'vexo install-service'. Remove it with 'vexo uninstall-service'."
UNIT = """{mark}
[Unit]
Description=Vexo voice control
PartOf=graphical-session.target
After=graphical-session.target pipewire.service ydotool.service
Wants=ydotool.service

[Service]
ExecStart="{python}" -m vexo run
Environment=PYTHONUNBUFFERED=1
NoNewPrivileges=yes
Restart=on-failure
RestartSec=5

[Install]
WantedBy=graphical-session.target
"""


def unit_path():
    return CONFIG_FILE.parent.parent / "systemd" / "user" / "vexo.service"


def unit_text() -> str:
    python = sys.executable.replace("%", "%%").replace("$", "$$")  # systemd expands both, even in quotes
    return UNIT.format(mark=MARK, python=python)


def _systemctl(*args: str) -> None:
    subprocess.run(["systemctl", "--user", *args], check=True, capture_output=True, text=True, timeout=30)


def install(now: bool = False, force: bool = False) -> str:
    """Write the unit; with now=True also enable it and start it. Returns what was done."""
    path = unit_path()
    if (path.exists() or path.is_symlink()) and not force:
        ours = path.is_file() and not path.is_symlink() and path.read_text().startswith(MARK)
        if not ours:
            raise RuntimeError(f"{path} already exists and was not written by Vexo. Use --force to replace it")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)  # a symlink is replaced, never written through
    path.write_text(unit_text())
    _systemctl("daemon-reload")
    if now:
        _systemctl("enable", "--now", "vexo.service")
        return f"wrote {path}, enabled it and started Vexo"
    return f"wrote {path}. Start it with: systemctl --user enable --now vexo"


def uninstall() -> str:
    path = unit_path()
    if not (path.exists() or path.is_symlink()):
        return "no Vexo service is installed"
    if path.is_file() and not path.is_symlink() and not path.read_text().startswith(MARK):
        raise RuntimeError(f"{path} was not written by Vexo, so it is left alone")
    try:
        _systemctl("disable", "--now", "vexo.service")
    except (subprocess.SubprocessError, OSError):
        pass  # not enabled, or systemd is not running: still remove the file
    path.unlink()
    _systemctl("daemon-reload")
    return f"stopped Vexo and removed {path}"

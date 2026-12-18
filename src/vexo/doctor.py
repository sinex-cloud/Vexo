"""`vexo doctor`: checks that everything Vexo needs is there and says how to fix what is not.

It never prints your email or anything you said. Exit code 1 means a required check failed."""

import json
import os
import shutil
import stat
import subprocess
import sys
from typing import NamedTuple
from urllib.parse import urlparse

from vexo import compositor, config
from vexo.errors import PACKAGES

OK, WARN, FAIL = "ok", "warn", "fail"


class Check(NamedTuple):
    name: str
    status: str  # OK, WARN or FAIL
    detail: str
    fix: str = ""


def _which(tool: str) -> str | None:
    return shutil.which(tool)


def _run(argv: list[str], timeout: float = 10) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)


def _tool(tool: str, why: str, required: bool = True) -> Check:
    if _which(tool):
        return Check(tool, OK, why)
    package = PACKAGES.get(tool, tool)
    fix = f"sudo pacman -S {package}" if not package.startswith("(") else "see its documentation"
    return Check(tool, FAIL if required else WARN, f"not found ({why})", fix)


def _python() -> Check:
    v = sys.version_info
    ok = (3, 12) <= (v.major, v.minor) < (3, 14)
    return Check("python", OK if ok else FAIL, f"{v.major}.{v.minor}.{v.micro}",
                 "" if ok else "Vexo needs Python 3.12 or 3.13 (uv picks one for you)")


def _claude() -> list[Check]:
    if not _which("claude"):
        return [Check("claude", FAIL, "the Claude Code CLI is not installed",
                      "install Claude Code from https://claude.com/claude-code, then run: claude")]
    try:
        out = json.loads(_run(["claude", "auth", "status"]).stdout)
        logged_in = bool(out.get("loggedIn"))
    except (ValueError, OSError, subprocess.SubprocessError):
        return [Check("claude login", WARN, "could not read the login state", "run: claude auth status")]
    if logged_in:
        return [Check("claude", OK, "installed and signed in")]  # the account name is never printed
    return [Check("claude login", FAIL, "not signed in", "run: claude   (and sign in with your Claude plan)")]


def _ydotool_socket() -> bool:
    """Is ydotoold listening? It does not need systemd, so look for its socket."""
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    paths = [os.environ.get("YDOTOOL_SOCKET") or "", f"{runtime}/.ydotool_socket", "/tmp/.ydotool_socket"]

    def mine(path: str) -> bool:  # a socket someone else made in /tmp does not count
        if not path or not os.path.exists(path):
            return False
        info = os.stat(path)
        return stat.S_ISSOCK(info.st_mode) and info.st_uid == os.getuid()

    return any(mine(p) for p in paths)


def _input() -> list[Check]:
    checks = [_tool("ydotool", "mouse clicks and keys")]
    active = _run(["systemctl", "--user", "is-active", "ydotool"]).stdout.strip() if _which("systemctl") else ""
    checks.append(Check("ydotool daemon", OK, "running") if active == "active" or _ydotool_socket() else Check(
        "ydotool daemon", FAIL, f"not running ({active or 'unknown'})",
        "systemctl --user enable --now ydotool   (without systemd: start ydotoold with your init system)"))
    writable = os.access("/dev/uinput", os.W_OK)
    checks.append(Check("/dev/uinput", OK, "writable") if writable else Check(
        "/dev/uinput", FAIL, "no permission to type or click",
        "sudo usermod -aG input $USER, then log out and in (and allow /dev/uinput for the input group)"))
    return checks


def _compositor() -> list[Check]:
    name = compositor.detect()
    if name is None:
        return [Check("compositor", WARN, "no Hyprland or Sway session found, so window and workspace commands are off",
                      "start Vexo from a Hyprland or Sway session (the systemd user service does this)")]
    tool = {"hyprland": "hyprctl", "sway": "swaymsg"}[name]
    if not _which(tool):
        return [_tool(tool, "window control")]
    try:
        if name == "hyprland":
            version = json.loads(_run(["hyprctl", "version", "-j"]).stdout).get("tag", "unknown")
        else:
            version = json.loads(_run(["swaymsg", "-r", "-t", "get_version"]).stdout).get("human_readable", "unknown")
    except (ValueError, OSError, subprocess.SubprocessError):
        return [Check("compositor", WARN, f"{name} is there, but its version could not be read")]
    return [Check("compositor", OK, f"{name}, {version}")]


def _models() -> list[Check]:
    from vexo import wake

    checks = []
    if wake.MODEL_FILE.exists():
        checks.append(Check("speaker model", OK, "downloaded"))
    else:
        checks.append(Check("speaker model", WARN, "not downloaded yet (about 26 MB)",
                            "vexo download-models"))
    checks.append(Check("your voice", OK, "enrolled") if wake.VOICE_FILE.exists() else Check(
        "your voice", WARN, "not enrolled, so anyone can wake Vexo", "vexo enroll"))
    hub = os.path.join(os.environ.get("HF_HOME") or os.path.expanduser("~/.cache/huggingface"), "hub")
    cached = os.path.isdir(hub) and any(name.startswith("models--Systran--faster-whisper") for name in os.listdir(hub))
    checks.append(Check("speech model", OK, "downloaded") if cached else Check(
        "speech model", WARN, "not downloaded yet (150 to 500 MB)",
        "vexo download-models"))
    return checks


def _system() -> list[Check]:
    checks = []
    free = shutil.disk_usage(config.DATA_DIR if config.DATA_DIR.exists() else config.DATA_DIR.parent
                             if config.DATA_DIR.parent.exists() else os.path.expanduser("~")).free
    gb = free / 1e9
    checks.append(Check("disk space", OK if gb >= 2 else WARN, f"{gb:.0f} GB free",
                        "" if gb >= 2 else "the models need about 1 GB"))
    gpu = _which("nvidia-smi")
    checks.append(Check("gpu", OK, "NVIDIA GPU found (fast speech on AC power)") if gpu else Check(
        "gpu", OK, "no NVIDIA GPU: Vexo uses the CPU with a smaller speech model"))
    state = _run(["systemctl", "--user", "is-active", "vexo"]).stdout.strip() if _which("systemctl") else ""
    checks.append(Check("service", OK, "vexo.service is running") if state == "active" else Check(
        "service", OK, "vexo.service is not running (fine if you start Vexo by hand)"))
    return checks


def _overlay() -> list[Check]:
    from vexo import status

    if status.overlay_installed():
        return [Check("overlay", OK, "the V overlay plugin is installed")]
    return [Check("overlay", WARN, "not installed: replies show as desktop popups instead",
                  "Omarchy only (optional): vexo install-overlay --now")]


def _config() -> list[Check]:
    if not config.problems:
        return [Check("config", OK, "no problems" if config.CONFIG_FILE.exists() else "using the defaults")]
    return [Check("config", WARN, problem, f"edit {config.CONFIG_FILE}") for problem in config.problems]


def _openai() -> list[Check]:
    from vexo.providers import endpoint

    model = config.settings["openai_model"]
    url, env = endpoint()
    if not model:
        return [Check("ai model", FAIL, "provider is openai but no model is chosen",
                      "set openai_model in ~/.config/vexo/config.toml, for example openai_model = \"gpt-4o-mini\"")]
    host = urlparse(url).hostname
    if host in {"localhost", "127.0.0.1", "::1"}:
        return [Check("ai model", OK, f"{model} on this machine ({host})")]  # no key needed
    if not os.environ.get(env):
        return [Check("ai model", FAIL, f"{model} at {host}, but ${env} is empty",
                      f"export {env}=... before starting Vexo (the service reads it from its environment)")]
    return [Check("ai model", OK, f"{model} at {host}, key found in ${env}")]


def _provider() -> list[Check]:
    return _claude() if config.settings["provider"] == "claude" else _openai()


def check_all() -> list[Check]:
    checks = [_python()]
    checks += _provider()
    checks += [_tool("grim", "screenshots"), _tool("wtype", "typing text"),
               _tool("pw-record", "the microphone"), _tool("wpctl", "volume"),
               _tool("notify-send", "desktop popups", required=False),
               _tool("brightnessctl", "the brightness commands", required=False),
               _tool("xdg-open", "opening websites by voice", required=False)]
    checks += _input() + _compositor() + _models() + _overlay() + _system() + _config()
    return checks


def _paint(text: str, code: str) -> str:
    """Colour for a terminal. Nothing for a pipe, a file or when NO_COLOR is set (https://no-color.org)."""
    if not sys.stdout.isatty() or os.environ.get("NO_COLOR"):
        return text
    return f"\033[{code}m{text}\033[0m"


def report(checks: list[Check], as_json: bool = False) -> int:
    """Print the results; returns the exit code (1 when something required failed)."""
    if as_json:
        print(json.dumps([c._asdict() for c in checks], indent=2))
    else:
        mark = {OK: ("  ok  ", "32"), WARN: (" warn ", "33"), FAIL: (" FAIL ", "1;31")}
        for c in checks:
            word, code = mark[c.status]
            print(f"[{_paint(word, code)}] {c.name}: {c.detail}")
            if c.fix and c.status != OK:
                print(f"           fix: {_paint(c.fix, '36')}")
        failed = sum(c.status == FAIL for c in checks)
        warned = sum(c.status == WARN for c in checks)
        print(f"\n{_paint(f'{failed} failed, {warned} warnings.', '1;33')}" if failed or warned
              else f"\n{_paint('Everything is ready.', '1;32')}")
    return 1 if any(c.status == FAIL for c in checks) else 0

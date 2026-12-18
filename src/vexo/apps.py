import configparser
import difflib
import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

DEFAULT_APP_DIRS = [Path("/usr/share/applications"), Path.home() / ".local/share/applications"]


@dataclass(frozen=True)
class App:
    name: str
    desktop_id: str


def list_apps(dirs: Sequence[Path] = DEFAULT_APP_DIRS) -> list[App]:
    apps = []
    for d in dirs:
        for f in sorted(Path(d).glob("*.desktop")):
            cp = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                cp.read(f, encoding="utf-8")
                entry = cp["Desktop Entry"]
            except (configparser.Error, KeyError, UnicodeDecodeError):
                continue
            if "true" in (entry.get("NoDisplay", "").lower(), entry.get("Hidden", "").lower()):
                continue
            if name := entry.get("Name"):
                apps.append(App(name, f.name))
    return apps


def match_app(query: str, apps: Sequence[App], cutoff: float = 0.6) -> App | None:
    q = query.strip().lower()
    for a in apps:
        if a.name.lower() == q:
            return a
    whole = [a for a in apps if q in re.findall(r"\w+", a.name.lower())]  # "writer" in "LibreOffice Writer"
    if whole:
        return whole[0] if len(whole) == 1 else None  # "code": do not guess between Visual Studio Code and Claude Code
    best, best_score = None, cutoff
    for a in apps:
        score = difflib.SequenceMatcher(None, q, a.name.lower()).ratio()
        if score > best_score:
            best, best_score = a, score
    return best


def launch_app(app: App) -> None:
    subprocess.Popen(
        ["gtk-launch", app.desktop_id],
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

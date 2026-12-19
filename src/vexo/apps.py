import configparser
import difflib
import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_APP_DIRS = [Path("/usr/share/applications"), Path.home() / ".local/share/applications"]


@dataclass(frozen=True)
class App:
    name: str
    desktop_id: str
    aliases: tuple[str, ...] = field(default=(), compare=False)  # the kind of app it says it is: "music player"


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
                generic = entry.get("GenericName", "").strip().lower()
                apps.append(App(name, f.name, (generic,) if generic else ()))
    return apps


def match_app(query: str, apps: Sequence[App], cutoff: float = 0.6) -> App | None:
    q = query.strip().lower()
    for a in apps:
        if a.name.lower() == q:
            return a
    kind = [a for a in apps if q in a.aliases]  # "music player", "image editor": the app says what it is
    if kind:
        return kind[0] if len(kind) == 1 else None  # two text editors: do not guess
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

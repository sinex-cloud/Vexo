"""Your own voice commands: a phrase and the program it runs, from ~/.config/vexo/commands.toml.

    [commands]
    "lock the screen" = "loginctl lock-session"
    "night light" = ["hyprctl", "dispatch", "exec", "hyprsunset"]

A text command is split into words like a shell would, but no shell runs it: no pipes, no `$VARIABLES`, no `&&`.
A mistake in one entry skips that entry and never stops Vexo."""

import os
import re
import shlex
import tomllib
from collections.abc import Callable
from pathlib import Path

from vexo.config import CONFIG_FILE

COMMANDS_FILE = CONFIG_FILE.parent / "commands.toml"
MAX_COMMANDS = 50
MAX_PHRASE_WORDS = 12


def normalize(text: str) -> str:
    """What was said, as plain lowercase words: the same form the fast lane matches on."""
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


def _argv(value) -> tuple[list[str] | None, str]:
    """The program and its arguments, or why the entry is no good."""
    if isinstance(value, str):
        try:
            argv = shlex.split(value)
        except ValueError as e:
            return None, f"a quote is not closed ({e})"
    elif isinstance(value, list) and all(isinstance(part, str) for part in value):
        argv = value
    else:
        return None, "must be text or a list of text"
    return (argv, "") if argv else (None, "is empty")


def load(
    path: Path = COMMANDS_FILE, reserved: Callable[[str], bool] = lambda phrase: False
) -> tuple[dict[str, list[str]], list[str]]:
    """The commands in the file, and a plain sentence for everything wrong with it."""
    try:
        with path.open("rb") as f:
            if os.fstat(f.fileno()).st_mode & 0o022:  # these programs run as you, on your voice
                return {}, [f"{path.name} is writable by other users, so none of its commands are used: chmod go-w {path}"]
            table = tomllib.load(f).get("commands", {})
    except FileNotFoundError:
        return {}, []
    except (OSError, tomllib.TOMLDecodeError) as e:
        return {}, [f"commands.toml could not be read ({e}); no custom commands"]
    found: dict[str, list[str]] = {}
    problems: list[str] = []
    for phrase, value in table.items():
        said = normalize(str(phrase))
        if not said:
            problems.append("a command has an empty phrase; skipped")
        elif len(said.split()) > MAX_PHRASE_WORDS:
            problems.append(f"command '{phrase[:30]}...' is too long (at most {MAX_PHRASE_WORDS} words); skipped")
        elif reserved(said):
            problems.append(f"command '{said}' is reserved (it already means stop, sleep or listen); skipped")
        elif len(found) >= MAX_COMMANDS:
            problems.append(f"at most {MAX_COMMANDS} commands are used; '{said}' and the rest were skipped")
            break
        else:
            argv, why = _argv(value)
            if argv is None:
                problems.append(f"command '{said}' {why}; skipped")
            else:
                found[said] = argv
    return found, problems

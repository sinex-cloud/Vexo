"""Settings. Override any of them in ~/.config/vexo/config.toml.

A mistake in that file never stops Vexo: the bad line is skipped, a warning is logged and shown by `vexo doctor`."""

import os
import tomllib
from difflib import get_close_matches
from pathlib import Path


def _xdg(variable: str, fallback: str) -> Path:
    return Path(os.environ.get(variable) or Path.home() / fallback)


CONFIG_FILE = _xdg("XDG_CONFIG_HOME", ".config") / "vexo" / "config.toml"
INSTRUCTIONS_FILE = CONFIG_FILE.parent / "instructions.txt"  # your own rules for Claude, one per line
DATA_DIR = _xdg("XDG_DATA_HOME", ".local/share") / "vexo"

def private_dir(path: Path, tighten_files: bool = False) -> Path:
    """Make the folder if needed and close it to everyone but you: it holds your voice print and what you said.

    tighten_files also closes the files directly inside it, which an older Vexo left readable by others."""
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.chmod(0o700)
    if tighten_files:
        for item in path.iterdir():
            if item.is_file() and not item.is_symlink():
                item.chmod(0o600)
    return path


_DEFAULTS = {
    "wake": "hey vexo",
    "window": 20.0,  # seconds it stays awake after a command or an answer
    "ask_window": 10.0,  # seconds it waits for the answer to a question from Claude
    "silence": 0.3,  # seconds of quiet that end a sentence
    "continue_wait": 4.0,  # after a sentence that stops mid-way ("search for"), seconds to wait for the rest
    "hold": 0.5,  # after a sentence that is meant for Claude, seconds to wait in case you go on
    "speech_model": "auto",  # small.en on a GPU or on battery, base.en on a CPU-only machine
    "speech_device": "auto",  # auto: the GPU only when plugged in; or "cuda" or "cpu"
    "speaker_threshold": 0.35,  # voice check when waking: higher is stricter
    "short_wake_threshold": 0.3,  # the same for a short wake ("Hey Vexo" alone): a second of speech scores lower
    "follow_up_threshold": 0.3,  # voice check once awake; your voice already opened the window
    "short_threshold": 0.2,  # voice check for a short follow-up or answer (3 words or fewer): one word embeds poorly
    "show_heard": False,  # a popup with what it heard, for every command (the overlay shows its state)
    "popups": False,  # also send replies as desktop popups; the overlay shows them already
    "compositor": "auto",  # window and workspace control: auto, hyprland or sway
    "provider": "claude",  # the AI: "claude" (your Claude plan), or openai, openrouter, gemini, ollama (an API; see the README)
    "claude_model": "sonnet",
    "openai_base_url": "",  # only for a service without a preset (LM Studio, vLLM ...); empty: the provider's own address
    "openai_model": "",  # the model name your service uses, for example gpt-4o-mini or llama3.2-vision
    "openai_key_env": "",  # the NAME of the environment variable that holds the key; empty: the provider's usual one
    "openai_vision": True,  # send screenshots to the model; turn off for models that cannot read images
    "confirm_terminal_commands": True,  # the AI needs your yes before it runs a command in a terminal (presses Return there)
    "show_marker": True,  # show a cursor arrow on the screen where the AI is about to click (needs the Omarchy overlay)
    "attach_screen": False,  # send a screenshot and the window list with each request (saves one model turn)
}
_CHOICES = {
    "speech_device": ("auto", "cuda", "cpu"),
    "compositor": ("auto", "hyprland", "sway"),
    "provider": ("claude", "openai", "openrouter", "gemini", "ollama"),
}
_SECONDS = ("window", "ask_window", "silence", "continue_wait", "hold")  # must be zero or more
# voice match scores run from -1 to 1
_SCORES = ("speaker_threshold", "short_wake_threshold", "follow_up_threshold", "short_threshold")


def _type_ok(default, value) -> bool:
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, float):  # 5 is fine where 5.0 is expected
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, type(default))


def check(user: dict) -> tuple[dict, list[str]]:
    """The settings with your values applied, and a plain sentence for everything wrong with them."""
    settings, problems = dict(_DEFAULTS), []
    for key, value in user.items():
        default = _DEFAULTS.get(key)
        if key not in _DEFAULTS:
            near = get_close_matches(key, _DEFAULTS, n=1)
            problems.append(f"unknown setting '{key}'" + (f", did you mean '{near[0]}'?" if near else ""))
        elif not _type_ok(default, value):
            problems.append(f"'{key}' must be {type(default).__name__}, got {value!r}; using {default!r}")
        elif key in _CHOICES and value not in _CHOICES[key]:
            problems.append(f"'{key}' must be one of {', '.join(_CHOICES[key])}, got {value!r}; using {default!r}")
        elif key in _SECONDS and value < 0:
            problems.append(f"'{key}' cannot be negative, got {value!r}; using {default!r}")
        elif key in _SCORES and not -1 <= value <= 1:
            problems.append(f"'{key}' must be between -1 and 1, got {value!r}; using {default!r}")
        else:
            settings[key] = float(value) if isinstance(default, float) else value
    return settings, problems


def load(path: Path = CONFIG_FILE) -> tuple[dict, list[str]]:
    try:
        with path.open("rb") as f:
            return check(tomllib.load(f))
    except FileNotFoundError:
        return dict(_DEFAULTS), []
    except (tomllib.TOMLDecodeError, OSError, UnicodeDecodeError) as e:
        return dict(_DEFAULTS), [f"cannot read {path}: {e}; using the defaults"]


settings, problems = load()

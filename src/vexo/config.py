"""Settings. Override any of them in ~/.config/vexo/config.toml."""

import tomllib
from pathlib import Path

CONFIG_FILE = Path.home() / ".config/vexo/config.toml"
INSTRUCTIONS_FILE = CONFIG_FILE.parent / "instructions.txt"  # your own rules for Claude, one per line
DATA_DIR = Path.home() / ".local/share/vexo"

_DEFAULTS = {
    "wake": "hey vexo",
    "window": 20.0,  # seconds it stays awake after a command or an answer
    "ask_window": 10.0,  # seconds it waits for the answer to a question from Claude
    "silence": 0.3,  # seconds of quiet that end a sentence
    "continue_wait": 4.0,  # after a sentence that stops mid-way ("search for"), seconds to wait for the rest
    "hold": 1.0,  # after a sentence that is meant for Claude, seconds to wait in case you go on
    "speech_model": "auto",  # small.en on a GPU or on battery, base.en on a CPU-only machine
    "speech_device": "auto",  # auto: the GPU only when plugged in; or "cuda" or "cpu"
    "speaker_threshold": 0.4,  # voice check when waking: higher is stricter
    "follow_up_threshold": 0.3,  # voice check once awake; your voice already opened the window
    "show_heard": False,  # a popup with what it heard, for every command (the bar shows its state)
    "popups": False,  # also send replies as desktop popups; the overlay shows them already
    "claude_model": "sonnet",
}


def load(path: Path = CONFIG_FILE) -> dict:
    try:
        with path.open("rb") as f:
            return _DEFAULTS | tomllib.load(f)
    except FileNotFoundError:
        return dict(_DEFAULTS)


settings = load()

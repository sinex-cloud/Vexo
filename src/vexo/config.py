"""Settings. Override any of them in ~/.config/vexo/config.toml."""

import tomllib
from pathlib import Path

CONFIG_FILE = Path.home() / ".config/vexo/config.toml"
DATA_DIR = Path.home() / ".local/share/vexo"

_DEFAULTS = {
    "wake": "hey vexo",
    "window": 8.0,  # seconds it keeps listening after waking
    "silence": 0.3,  # seconds of quiet that end a sentence
    "continue_wait": 3.0,  # after a sentence that stops mid-way ("search for"), seconds to wait for the rest
    "speech_model": "auto",  # small.en on a GPU, base.en on the CPU
    "speaker_threshold": 0.4,  # voice check when waking: higher is stricter
    "follow_up_threshold": 0.3,  # voice check once awake; your voice already opened the window
    "claude_model": "sonnet",
}


def load(path: Path = CONFIG_FILE) -> dict:
    try:
        with path.open("rb") as f:
            return _DEFAULTS | tomllib.load(f)
    except FileNotFoundError:
        return dict(_DEFAULTS)


settings = load()

"""Settings. Override any of them in ~/.config/vexo/config.toml."""

import tomllib
from pathlib import Path

CONFIG_FILE = Path.home() / ".config/vexo/config.toml"
DATA_DIR = Path.home() / ".local/share/vexo"

_DEFAULTS = {
    "wake": "hey vexo",
    "window": 8.0,  # seconds it keeps listening after waking
    "silence": 0.3,  # seconds of quiet that end a sentence
    "speech_model": "auto",  # small.en on a GPU, base.en on the CPU
    "speaker_threshold": 0.4,  # voice check: higher is stricter
    "claude_model": "sonnet",
}


def load(path: Path = CONFIG_FILE) -> dict:
    try:
        with path.open("rb") as f:
            return _DEFAULTS | tomllib.load(f)
    except FileNotFoundError:
        return dict(_DEFAULTS)


settings = load()

"""The models Vexo downloads (never bundled): what is missing, what it costs, and downloading only after you agreed."""

import os
from collections.abc import Callable
from typing import NamedTuple

from vexo import speech, wake


class Model(NamedTuple):
    name: str
    size: str  # approximate, for the question "download this?"
    source: str
    present: bool
    fetch: Callable[[], None]


_SPEECH_SIZE = {"tiny.en": "75 MB", "base.en": "150 MB", "small.en": "500 MB", "medium.en": "1.5 GB"}


def _hub() -> str:
    return os.path.join(os.environ.get("HF_HOME") or os.path.expanduser("~/.cache/huggingface"), "hub")


def _speech_cached(name: str) -> bool:
    hub = _hub()
    return os.path.isdir(hub) and any(entry == f"models--Systran--faster-whisper-{name}" for entry in os.listdir(hub))


def _fetch_speech(name: str) -> None:
    from faster_whisper.utils import download_model

    download_model(name)


def needed() -> list[Model]:
    """The models this machine needs: the voice check, and the speech model it will use right now."""
    name = speech.wanted_model()
    return [
        Model("voice check model (WeSpeaker)", "26 MB", wake.MODEL_URL, wake.MODEL_FILE.exists(), wake.download_model),
        Model(f"speech model ({name})", _SPEECH_SIZE.get(name, "a few hundred MB"),
              f"huggingface.co/Systran/faster-whisper-{name}", _speech_cached(name), lambda: _fetch_speech(name)),
    ]


def missing() -> list[Model]:
    return [m for m in needed() if not m.present]


def ensure(ask: Callable[[str], str], say: Callable[[str], None], interactive: bool) -> bool:
    """True when every needed model is there. Asks before downloading; without a person to ask (the service) it only explains."""
    todo = missing()
    if not todo:
        return True
    say("Vexo needs to download:\n" + "\n".join(f"  - {m.name}, about {m.size}, from {m.source}" for m in todo))
    if not interactive:
        say("Run `vexo setup` (or `vexo download-models`) once to download them.")
        return False
    answer = ask("Download now? [Y/n] ").strip().lower()
    if answer and not answer.startswith("y"):
        return False
    for m in todo:
        say(f"Downloading {m.name} ...")
        m.fetch()
    return True

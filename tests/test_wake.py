import numpy as np
import pytest

from vexo import wake


@pytest.mark.parametrize("text,command", [
    ("Hey Vexo, close this.", "close this."),
    ("Hey, vex oh close this", "close this"),
    ("hey vexel open browser", "open browser"),
    ("Hey Vex, open browser", "open browser"),
    ("Hey Vexo.", ""),
    ("Hey Vexo, type Hello World.", "type Hello World."),
])
def test_addressed(text, command):
    assert wake.strip_wake(text) == command


@pytest.mark.parametrize("text", ["hey alex", "hey vector graphics", "close this", "hey there", ""])
def test_not_addressed(text):
    assert wake.strip_wake(text) is None


def test_voice_check(tmp_path, monkeypatch):
    monkeypatch.setattr(wake, "VOICE_FILE", tmp_path / "voice.npy")
    pcm = np.zeros(16000, np.int16)
    assert wake.is_owner(pcm)  # not enrolled yet
    np.save(wake.VOICE_FILE, np.array([1.0, 0.0]))
    monkeypatch.setattr(wake, "embed", lambda _: np.array([0.9, 0.1]))
    assert wake.is_owner(pcm)
    monkeypatch.setattr(wake, "embed", lambda _: np.array([0.0, 1.0]))
    assert not wake.is_owner(pcm)

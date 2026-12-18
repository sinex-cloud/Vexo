"""Microphone capture, recordings and level checks."""

import io
import time
import types
import wave

import numpy as np
import pytest

from vexo import audio, errors
from vexo.audio import FRAME, record_utterance


def loud(frame):
    return bool(frame.any())


def frames(pattern):  # "s" = speech, "." = silence
    return iter([np.full(FRAME, 1 if c == "s" else 0, np.int16) for c in pattern])


def test_stops_after_silence():
    it = frames("..sss.....sss")
    pcm = record_utterance(it, loud, silence=0.256)  # 4 quiet frames
    assert pcm is not None


def test_silence_ends_the_sentence_and_keeps_the_start():
    it = frames("." * 20 + "sss" + "." * 8 + "sss")
    pcm = record_utterance(it, loud, silence=0.64)
    assert len(list(it)) == 3
    assert len(pcm) > 11 * FRAME  # includes audio from before speech was detected


def test_nothing_said():
    assert record_utterance(frames("." * 100), loud, wait=2.0) is None


def test_microphone_is_read_ahead_so_transcribing_loses_nothing(monkeypatch):
    stdout = io.BytesIO(bytes(audio.FRAME * 2 * 5))
    proc = types.SimpleNamespace(stdout=stdout, kill=lambda: None, wait=lambda: None)
    monkeypatch.setattr(audio.subprocess, "Popen", lambda *a, **k: proc)
    mic = audio.frames()
    next(mic)
    time.sleep(0.2)  # the consumer is busy; the reader must keep going
    assert stdout.tell() == audio.FRAME * 2 * 5
    assert len(list(mic)) == 4


def test_a_recording_keeps_the_audio_and_the_heard_text(tmp_path):
    pcm = (np.arange(16000) % 100).astype(np.int16)
    audio.save(pcm, "scroll down", tmp_path / "rec")
    [wav] = (tmp_path / "rec").glob("*.wav")
    with wave.open(str(wav)) as w:
        assert w.getframerate() == 16000 and w.getnframes() == 16000
        assert np.array_equal(np.frombuffer(w.readframes(16000), np.int16), pcm)
    assert wav.with_suffix(".txt").read_text() == "scroll down\n"
    assert (tmp_path / "rec").stat().st_mode & 0o077 == 0  # private to the user


def test_recordings_do_not_overwrite_each_other(tmp_path):
    for _ in range(3):
        audio.save(np.zeros(160, np.int16), "x", tmp_path)
    assert len(list(tmp_path.glob("*.wav"))) == 3


def test_missing_pw_record_is_friendly(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError(2, "no such file")
    monkeypatch.setattr(audio.subprocess, "Popen", boom)
    with pytest.raises(errors.ToolMissing):
        next(audio.frames())


@pytest.mark.parametrize("samples,verdict", [
    (np.full(16000, 32767, np.int16), "too loud"),
    (np.full(16000, 24000, np.int16), "too loud"),  # -2.7 dB peak: no room left
    (np.full(16000, 6000, np.int16), "good"),  # -15 dB
    (np.full(16000, 800, np.int16), "too quiet"),  # -32 dB
])
def test_mic_verdict(samples, verdict):
    assert audio.mic_verdict(samples).startswith(verdict)

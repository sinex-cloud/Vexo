"""Waking: the wake phrase, the voice check, the speaker model download."""

import numpy as np
import pytest

from vexo import wake
from vexo.wake import strip_wake


def test_follow_ups_use_the_softer_voice_check(tmp_path, monkeypatch):
    monkeypatch.setattr(wake, "VOICE_FILE", tmp_path / "voice.npy")
    np.save(wake.VOICE_FILE, np.array([1.0, 0.0]))
    monkeypatch.setitem(wake.settings, "speaker_threshold", 0.4)
    monkeypatch.setitem(wake.settings, "follow_up_threshold", 0.3)
    monkeypatch.setattr(wake, "embed", lambda _: np.array([0.35, np.sqrt(1 - 0.35**2)]))
    pcm = np.zeros(16000, np.int16)
    assert not wake.is_owner(pcm) and wake.is_owner(pcm, follow_up=True)


def _scored(tmp_path, monkeypatch, score):
    monkeypatch.setattr(wake, "VOICE_FILE", tmp_path / "voice.npy")
    np.save(wake.VOICE_FILE, np.array([1.0, 0.0]))
    monkeypatch.setitem(wake.settings, "speaker_threshold", 0.4)
    monkeypatch.setitem(wake.settings, "follow_up_threshold", 0.3)
    monkeypatch.setitem(wake.settings, "short_threshold", 0.2)
    monkeypatch.setattr(wake, "embed", lambda _: np.array([score, np.sqrt(1 - score**2)]))
    return np.zeros(16000, np.int16)


def test_a_short_follow_up_gets_the_softest_voice_check(tmp_path, monkeypatch):
    """One word gives the voice model little to work on: your own "yes" scored 0.28 and 0.30 in a real test."""
    pcm = _scored(tmp_path, monkeypatch, 0.25)
    assert wake.is_owner(pcm, follow_up=True, heard="Yes!")
    assert wake.is_owner(pcm, follow_up=True, heard="no don't do")  # three words still count as short
    assert not wake.is_owner(pcm, follow_up=True, heard="open the browser and go to the docs")


def test_a_short_wake_gets_a_gentler_check_than_a_long_one(tmp_path, monkeypatch):
    """A bare "Hey Vexo" is about a second of speech and scores lower: in a day of real use 14 near misses sat
    between 0.30 and 0.40 against a limit of 0.40."""
    pcm = _scored(tmp_path, monkeypatch, 0.32)
    monkeypatch.setitem(wake.settings, "speaker_threshold", 0.35)
    monkeypatch.setitem(wake.settings, "short_wake_threshold", 0.3)
    assert wake.is_owner(pcm, heard="Hey Vexo")
    assert wake.is_owner(pcm, heard="Hey Vexo.")
    assert not wake.is_owner(pcm, heard="Hey Vexo, open the browser")  # a longer sentence has more to judge by


def test_a_short_wake_from_another_voice_is_still_refused(tmp_path, monkeypatch):
    pcm = _scored(tmp_path, monkeypatch, 0.25)
    monkeypatch.setitem(wake.settings, "short_wake_threshold", 0.3)
    assert not wake.is_owner(pcm, heard="Hey Vexo")
    assert not wake.is_owner(pcm, heard="yes")


def test_ignored_speech_is_shown_so_the_threshold_can_be_judged(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(wake, "VOICE_FILE", tmp_path / "voice.npy")
    np.save(wake.VOICE_FILE, np.array([1.0, 0.0]))
    monkeypatch.setattr(wake, "embed", lambda _: np.array([0.0, 1.0]))
    from vexo import log as vlog

    vlog.set_debug(True)  # the words you said are only logged in debug mode
    try:
        wake.is_owner(np.zeros(16000, np.int16), heard="scroll down")
    finally:
        vlog.set_debug(False)
    err = capsys.readouterr().err
    assert "(ignored)" in err and "scroll down" in err


def test_ignored_speech_text_is_not_logged_at_the_normal_level(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(wake, "VOICE_FILE", tmp_path / "voice.npy")
    np.save(wake.VOICE_FILE, np.array([1.0, 0.0]))
    monkeypatch.setattr(wake, "embed", lambda _: np.array([0.0, 1.0]))
    wake.is_owner(np.zeros(16000, np.int16), heard="my secret sentence")
    err = capsys.readouterr().err
    assert "(ignored)" in err and "secret" not in err


def test_download_rejects_a_file_with_the_wrong_checksum(monkeypatch, tmp_path):
    monkeypatch.setattr(wake, "MODEL_FILE", tmp_path / "speaker.onnx")
    monkeypatch.setattr(wake, "DATA_DIR", tmp_path)
    monkeypatch.setattr(wake.urllib.request, "urlretrieve", lambda url, dest: open(dest, "wb").write(b"not the model"))
    with pytest.raises(RuntimeError, match="checksum"):
        wake.download_model()
    assert not wake.MODEL_FILE.exists() and not list(tmp_path.glob("*.part"))


def test_download_keeps_a_file_with_the_right_checksum(monkeypatch, tmp_path):
    monkeypatch.setattr(wake, "MODEL_FILE", tmp_path / "speaker.onnx")
    monkeypatch.setattr(wake, "DATA_DIR", tmp_path)
    monkeypatch.setattr(wake, "MODEL_SHA256", wake.hashlib.sha256(b"model").hexdigest())
    monkeypatch.setattr(wake.urllib.request, "urlretrieve", lambda url, dest: open(dest, "wb").write(b"model"))
    wake.download_model()
    assert wake.MODEL_FILE.read_bytes() == b"model"


def test_download_network_failure_is_a_clear_error(monkeypatch, tmp_path):
    monkeypatch.setattr(wake, "MODEL_FILE", tmp_path / "speaker.onnx")
    monkeypatch.setattr(wake, "DATA_DIR", tmp_path)

    def offline(url, dest):
        raise OSError("network is unreachable")
    monkeypatch.setattr(wake.urllib.request, "urlretrieve", offline)
    with pytest.raises(RuntimeError, match="could not download"):
        wake.download_model()


def test_the_pinned_checksum_matches_the_model_in_use():
    from pathlib import Path
    real = Path.home() / ".local/share/vexo/speaker.onnx"
    if not real.exists():
        pytest.skip("speaker model not downloaded on this machine")
    assert wake._sha256(real) == wake.MODEL_SHA256


@pytest.mark.parametrize("said", ["A video of that is online.", "A veto would stop it."])
def test_ordinary_speech_does_not_wake(said):
    assert strip_wake(said) is None


@pytest.mark.parametrize("text", [
    "Vexo, scroll down", "Vexo scroll down", "Vex, open browser", "vexa go back", "Vexo.", "vexo",
    "I was telling him about Vexo, it is fast", "Vexo is a nice name",
])
def test_the_name_alone_does_not_wake_it(text):
    assert wake.strip_wake(text) is None


@pytest.mark.parametrize("text,command", [
    ("Hay Vexo, go back", "go back"), ("Hei Vexo open the browser", "open the browser"),
    ("Hi Vexo, scroll down", "scroll down"), ("HEY VEXO", ""),
    ("Ay Vexo, go back", "go back"), ("Ey Vexo.", ""), ("Eh Vexo, scroll down", "scroll down"),  # a clipped "hey"
])
def test_the_spellings_of_hey_wake_it(text, command):
    assert wake.strip_wake(text) == command


@pytest.mark.parametrize("text", [
    "A veto would stop it.", "vector graphics", "next tab", "Texas is big", "I like vexo", "vexing problem",
])
def test_other_speech_still_does_not_wake(text):
    assert wake.strip_wake(text) is None


def test_level_is_shown_next_to_the_voice_score(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(wake, "VOICE_FILE", tmp_path / "voice.npy")
    np.save(wake.VOICE_FILE, np.array([1.0, 0.0]))
    monkeypatch.setattr(wake, "embed", lambda _: np.array([1.0, 0.0]))
    wake.is_owner(np.full(16000, 3277, np.int16))  # 10% of full scale = -20 dBFS
    assert "-20 dB" in capsys.readouterr().err


def test_clipping_is_called_out_in_the_log(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(wake, "VOICE_FILE", tmp_path / "voice.npy")
    np.save(wake.VOICE_FILE, np.array([1.0, 0.0]))
    monkeypatch.setattr(wake, "embed", lambda _: np.array([1.0, 0.0]))
    loud = np.full(16000, 32767, np.int16)  # every sample at full scale
    wake.is_owner(loud)
    assert "too loud" in capsys.readouterr().err
    wake.is_owner(np.full(16000, 3000, np.int16))
    assert "too loud" not in capsys.readouterr().err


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


@pytest.mark.parametrize("said", [
    "Okay, Vexo, I want you to search for Colonel Hunter", "OK Vexo open the browser", "Hello Vexo, scroll down",
    "alexo, open the browser", "and Vexo, scroll down", "Yo Vexo, close this",
    "A Vexo, go back", "He vexes me", "Okay, open the browser",
    "Hello there", "alexa, open the browser", "okay", "and then open the browser",
])
def test_only_hey_vexo_wakes_it(said):
    """Real use: "okay Vexo" and a bare "Vexo" woke it while the user talked about it or to someone else."""
    assert strip_wake(said) is None


def test_enrollment_includes_quiet_and_short_samples(tmp_path, monkeypatch):
    """In a real test the quiet "Hey Vexo" scored 0.33 to 0.53 against a print made only from normal speech:
    6 of 16 were missed. Adding quiet samples lifted held-out quiet scores to 0.52 and above."""
    monkeypatch.setattr(wake, "VOICE_FILE", tmp_path / "voice.npy")
    said, heard = [], []

    def record(sentence):
        heard.append(sentence)
        return np.full(16000, len(heard), np.int16)  # a different "voice" for every sample

    monkeypatch.setattr(wake, "embed", lambda pcm: np.array([float(pcm[0]), 1.0]))
    wake.enroll(record=record, say=said.append)
    text = "\n".join(said)
    assert "quietly" in text and "Yes." in heard and "No." in heard
    assert sum("Hey Vexo" in s for s in heard) >= 8
    saved = np.load(wake.VOICE_FILE)
    assert saved.shape == (2,) and saved[0] > 0  # the mean of unit vectors


def test_enrollment_stops_when_nothing_is_heard(tmp_path, monkeypatch):
    monkeypatch.setattr(wake, "VOICE_FILE", tmp_path / "voice.npy")
    monkeypatch.setattr(wake, "embed", lambda pcm: np.array([1.0, 0.0]))
    with pytest.raises(SystemExit, match="Heard nothing"):
        wake.enroll(record=lambda sentence: None, say=lambda *_: None)
    assert not wake.VOICE_FILE.exists()

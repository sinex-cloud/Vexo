"""Speech to text: noise filter, unfinished sentences, device and model choice."""

import numpy as np
import pytest

from vexo import speech
from vexo.speech import clean


def _supply(root, name, kind, online):
    d = root / name
    d.mkdir()
    (d / "type").write_text(kind + "\n")
    if online is not None:
        (d / "online").write_text(f"{online}\n")


@pytest.mark.parametrize("noise", [
    "Vexo, workspace, scroll", "Vexo, workspace, scroll.", "Eh...", "Hmm.", "Okay, good.", "Good.",
    "Mm-hmm.", "Okay, cool.",
])
def test_more_noise_inventions_are_dropped(noise):
    assert speech.clean(noise) == ""


def test_real_commands_with_the_same_words_survive():
    assert speech.clean("Scroll down.") == "Scroll down."
    assert speech.clean("Go to workspace two.") == "Go to workspace two."


@pytest.mark.parametrize("text", [
    "now open the", "to go back to", "search for", "Search for the...", "Then you use...",
    "Remove colon and replace it with...", "Hey Vexo,",
])
def test_unfinished(text):
    assert speech.unfinished(text)


@pytest.mark.parametrize("text", ["close this", "Scroll down.", "Open the browser", "click on that", "turn it on", ""])
def test_finished(text):
    assert not speech.unfinished(text)


@pytest.mark.parametrize("word", ["Alright.", "All right.", "Perfect."])
def test_confirmation_words_are_not_filtered(word):
    assert speech.clean(word) == word


@pytest.mark.parametrize("text", ["what are you looking at", "what is this", "what is it"])
def test_questions_ending_in_ordinary_words_are_finished(text):
    assert not speech.unfinished(text)


@pytest.mark.parametrize("noise", [
    "Thank you very much.", "Thank you. Thank you.", "Okay.", "Yeah.", "Bye-bye.",
    "So...", "*coughs*",
])
def test_noise_inventions_are_dropped(noise):
    assert speech.clean(noise) == ""


def test_yes_and_no_survive_the_noise_filter():
    assert speech.clean("Yes.") == "Yes." and speech.clean("No.") == "No."


def test_the_name_alone_is_kept_so_it_can_wake_vexo():
    # Whisper can invent the name from noise, but only your voice gets past the voice check
    assert speech.clean("Vexo.") == "Vexo." and speech.clean("vexo") == "vexo"
    assert speech.clean("Vexo, workspace, scroll") == ""  # its repeated hotwords are still dropped


def test_quiet_speech_is_brought_up_before_whisper_hears_it():
    quiet = np.full(16000, 300, np.int16)  # peak about -40 dBFS
    x = speech.prepare(quiet)
    assert x.dtype == np.float32 and 0.85 < np.abs(x).max() <= 0.9001


def test_loud_speech_is_not_changed_and_silence_is_not_blown_up():
    loud = np.full(16000, 20000, np.int16)
    assert np.allclose(speech.prepare(loud), loud / 32768)
    hiss = np.full(16000, 3, np.int16)  # nothing said: do not amplify the noise floor to full scale
    assert np.abs(speech.prepare(hiss)).max() < 0.05


def test_on_battery_means_the_mains_adapter_is_not_online(tmp_path):
    assert speech.on_battery(tmp_path) is False  # no information: assume plugged in
    _supply(tmp_path, "BAT0", "Battery", None)
    _supply(tmp_path, "AC", "Mains", 0)
    assert speech.on_battery(tmp_path) is True
    (tmp_path / "AC" / "online").write_text("1\n")
    assert speech.on_battery(tmp_path) is False


@pytest.mark.parametrize("device,battery,gpu", [
    ("auto", False, True), ("auto", True, False), ("cuda", True, True), ("cpu", False, False),
])
def test_the_gpu_is_used_when_plugged_in(device, battery, gpu, monkeypatch):
    monkeypatch.setitem(speech.settings, "speech_device", device)
    monkeypatch.setattr(speech, "on_battery", lambda *a: battery)
    assert speech.use_gpu() is gpu


def test_the_accurate_model_also_runs_on_the_cpu_when_that_is_a_choice(monkeypatch):
    monkeypatch.setitem(speech.settings, "speech_model", "auto")
    assert speech.model_name("battery") == "small.en" and speech.model_name("cpu") == "base.en"


def test_junk_is_dropped():
    assert [clean(t) for t in ["you", "Thank you.", "[BLANK_AUDIO]", "  ", "..."]] == [""] * 5


def test_real_speech_is_kept():
    assert clean(" Close this. ") == "Close this."


def test_bigger_model_only_on_the_gpu(monkeypatch):
    monkeypatch.setitem(speech.settings, "speech_model", "auto")
    assert speech.model_name("cuda") == "small.en" and speech.model_name("cpu") == "base.en"
    monkeypatch.setitem(speech.settings, "speech_model", "medium.en")
    assert speech.model_name("cpu") == "medium.en"

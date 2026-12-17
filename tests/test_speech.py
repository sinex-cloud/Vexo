from vexo import speech
from vexo.speech import clean


def test_junk_is_dropped():
    assert [clean(t) for t in ["you", "Thank you.", "[BLANK_AUDIO]", "  ", "..."]] == [""] * 5


def test_real_speech_is_kept():
    assert clean(" Close this. ") == "Close this."


def test_bigger_model_only_on_the_gpu(monkeypatch):
    monkeypatch.setitem(speech.settings, "speech_model", "auto")
    assert speech.model_name("cuda") == "small.en" and speech.model_name("cpu") == "base.en"
    monkeypatch.setitem(speech.settings, "speech_model", "medium.en")
    assert speech.model_name("cpu") == "medium.en"

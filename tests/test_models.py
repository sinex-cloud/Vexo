"""Model downloads: nothing is fetched before you agree, and a service without a person only explains."""

import pytest

from vexo import models, speech, wake


@pytest.fixture
def fresh(tmp_path, monkeypatch):
    """No model on disk; downloads are recorded, never made."""
    fetched = []
    monkeypatch.setattr(wake, "MODEL_FILE", tmp_path / "speaker.onnx")
    monkeypatch.setattr(wake, "download_model", lambda: fetched.append("speaker"))
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))
    monkeypatch.setattr(models, "_fetch_speech", lambda name: fetched.append(name))
    monkeypatch.setattr(speech, "use_gpu", lambda: False)
    return fetched


def test_it_lists_what_is_missing_with_sizes_and_sources(fresh):
    said = []
    assert models.ensure(lambda p: "n", said.append, interactive=True) is False
    text = "\n".join(said)
    assert "voice check model" in text and "26 MB" in text and "speech model (base.en)" in text and "150 MB" in text
    assert "huggingface.co/Systran/faster-whisper-base.en" in text and "github.com/k2-fsa" in text
    assert fresh == []  # no answer, no download


def test_yes_downloads_everything_missing(fresh):
    assert models.ensure(lambda p: "y", lambda t: None, interactive=True) is True
    assert fresh == ["speaker", "base.en"]


def test_enter_alone_means_yes(fresh):
    assert models.ensure(lambda p: "", lambda t: None, interactive=True) is True and len(fresh) == 2


def test_the_service_never_downloads_it_only_says_how(fresh):
    said = []
    assert models.ensure(lambda p: pytest.fail("must not ask"), said.append, interactive=False) is False
    assert fresh == [] and "vexo setup" in said[-1]


def test_nothing_to_do_when_everything_is_there(fresh, tmp_path):
    (tmp_path / "speaker.onnx").write_text("x")
    (tmp_path / "hf" / "hub" / "models--Systran--faster-whisper-base.en").mkdir(parents=True)
    assert models.missing() == []
    assert models.ensure(lambda p: pytest.fail("must not ask"), lambda t: pytest.fail("silent"), interactive=False) is True


def speech_model():
    return next(m.name for m in models.needed() if m.name.startswith("speech model"))


def test_the_speech_model_follows_the_machine(fresh, monkeypatch):
    monkeypatch.setattr(speech, "use_gpu", lambda: True)
    assert speech_model() == "speech model (small.en)"  # a GPU runs the bigger model
    monkeypatch.setattr(speech, "use_gpu", lambda: False)
    monkeypatch.setattr(speech, "on_battery", lambda: True)
    assert speech_model() == "speech model (small.en)"  # on battery it picks the CPU on purpose, with the bigger model
    monkeypatch.setattr(speech, "on_battery", lambda: False)
    assert speech_model() == "speech model (base.en)"  # no GPU at all: the smaller model

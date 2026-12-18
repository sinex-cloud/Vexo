"""The listening loop: sentences, waiting for more, replies on screen, microphone recovery."""

import json
import types

import numpy as np
import pytest

from vexo import audio, runner, speech, status
from vexo.config import settings


def _listen(monkeypatch, parts):
    """parts: (audio length, text heard so far) for each piece the microphone delivers."""
    pieces = iter([np.zeros(n, np.int16) for n, _ in parts] + [None])
    waits = []

    def record(frames, is_speech, wait=8.0, silence=0.3, limit=30.0):
        waits.append(wait)
        return next(pieces)

    texts = {sum(n for n, _ in parts[:i + 1]): t for i, (_, t) in enumerate(parts)}
    monkeypatch.setattr(audio, "record_utterance", record)
    monkeypatch.setattr(speech, "transcribe", lambda pcm: texts.get(len(pcm), ""))
    return waits


def _read(tmp_path):
    return json.loads((tmp_path / "vexo" / "state.json").read_text())


def test_a_cut_sentence_is_joined_with_what_follows(monkeypatch):
    waits = _listen(monkeypatch, [(100, "Search for"), (50, "Search for kandle charts")])
    pcm, text, *_ = runner.sentence(iter(()), None)
    assert text == "Search for kandle charts" and len(pcm) == 150
    assert waits == [float("inf"), settings["continue_wait"]]  # waits for more only after an unfinished sentence


def test_an_unfinished_sentence_is_used_if_nothing_follows(monkeypatch):
    _listen(monkeypatch, [(100, "Search for")])
    assert runner.sentence(iter(()), None)[1] == "Search for"


def test_a_finished_sentence_does_not_wait(monkeypatch):
    waits = _listen(monkeypatch, [(100, "Scroll down")])
    assert runner.sentence(iter(()), None)[1] == "Scroll down" and waits == [float("inf")]


def test_joining_stops_after_a_few_pieces(monkeypatch):
    monkeypatch.setattr(speech, "transcribe", lambda pcm: "and")
    monkeypatch.setattr(audio, "record_utterance", lambda *a, **k: np.zeros(10, np.int16))
    pcm, *_ = runner.sentence(iter(()), None)
    assert len(pcm) == 60  # first piece plus five more


def test_spoken_at_is_when_the_first_piece_was_heard(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(runner, "time", types.SimpleNamespace(monotonic=lambda: now[0]))
    pieces = iter([np.zeros(16000, np.int16), np.zeros(16000, np.int16)])

    def record(*a, **k):
        piece = next(pieces)
        now[0] += 5  # the pause and the second piece take time
        return piece

    monkeypatch.setattr(audio, "record_utterance", record)
    monkeypatch.setattr(speech, "transcribe", lambda pcm: "search for" if len(pcm) == 16000 else "search for cats")
    _, text, spoken_at, _ = runner.sentence(iter(()), None)
    assert text == "search for cats" and spoken_at == 104.0  # 1 s of speech ending when the first piece was recorded, not later


def test_background_speech_is_not_held_back_to_wait_for_more(monkeypatch):
    waits = _listen(monkeypatch, [(100, "and then the")])
    assert runner.sentence(iter(()), None, wait_for_more=lambda text: 0)[1] == "and then the"
    assert waits == [float("inf")]


def test_lost_microphone_is_reopened_a_few_times_then_gives_up(monkeypatch, capsys):
    from vexo import runner

    slept = []
    monkeypatch.setattr(runner.time, "sleep", slept.append)
    monkeypatch.setattr(audio, "frames", lambda: iter([np.zeros(1280, np.int16)]))

    class Quiet:
        def mode(self):
            return "sleeping"

    assert list(runner.reopen_mic(1, Quiet()))  # a working new stream
    assert slept == [runner.MIC_RETRY_WAIT]
    assert "reopening (1/3)" in capsys.readouterr().err
    with pytest.raises(SystemExit, match="could not be reopened"):
        runner.reopen_mic(runner.MIC_RETRIES + 1, Quiet())


def test_without_the_overlay_replies_are_popups(tmp_path, monkeypatch):
    from vexo import runner, status
    from vexo.config import settings

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    popups = []
    monkeypatch.setattr(runner.desktop, "notify", popups.append)
    monkeypatch.setitem(settings, "popups", False)
    monkeypatch.setattr(status, "overlay_installed", lambda: False)
    runner.announce("Done")
    assert popups == ["Done"]
    status.clear()


def test_patience():
    hold, cont = settings["hold"], settings["continue_wait"]
    assert runner.patience("close this", awake=False) == 0  # not for Vexo
    assert runner.patience("Hey Vexo.", awake=False) == 0  # only the wake word
    assert runner.patience("Hey Vexo, scroll down", awake=False) == 0  # a complete fast command
    assert runner.patience("Hey Vexo, find a video of the", awake=False) == cont
    assert runner.patience("Hey Vexo, find the video", awake=False) == hold  # Claude will get it: wait a moment
    assert runner.patience("There is a short", awake=True) == hold
    assert runner.patience("scroll down", awake=True) == 0


def test_a_complete_sentence_for_claude_waits_a_moment_for_more(monkeypatch):
    pieces = iter([np.zeros(100, np.int16), np.zeros(50, np.int16), None])
    waits = []
    monkeypatch.setattr(audio, "record_utterance", lambda *a, wait=0, **k: waits.append(wait) or next(pieces))
    monkeypatch.setattr(speech, "transcribe", lambda pcm: "find the video" if len(pcm) == 100 else "find the video of Sam")
    _, text, *_ = runner.sentence(iter(()), None, wait_for_more=lambda t: 1.0)
    assert text == "find the video of Sam" and waits == [float("inf"), 1.0, 1.0]


def test_the_end_of_speech_is_taken_before_the_wait_for_more(monkeypatch):
    now = [10.0]
    monkeypatch.setattr(runner, "time", types.SimpleNamespace(monotonic=lambda: now[0]))
    pieces = iter([np.zeros(16000, np.int16), None])

    def record(*a, wait=0, **k):
        piece = next(pieces)
        now[0] += 1.0 if piece is None else 0  # the 1 s of waiting for more
        return piece

    monkeypatch.setattr(audio, "record_utterance", record)
    monkeypatch.setattr(speech, "transcribe", lambda pcm: "find the video")
    heard = runner.sentence(iter(()), None, wait_for_more=lambda t: 1.0)
    assert heard.ended_at == 10.0 and now[0] == 11.0


def test_end_of_speech_moves_when_you_go_on(monkeypatch):
    now = [10.0]
    monkeypatch.setattr(runner, "time", types.SimpleNamespace(monotonic=lambda: now[0]))
    pieces = iter([np.zeros(16000, np.int16), np.zeros(16000, np.int16), None])

    def record(*a, **k):
        piece = next(pieces)
        now[0] += 2.5  # time passes while it listens
        return piece

    monkeypatch.setattr(audio, "record_utterance", record)
    monkeypatch.setattr(speech, "transcribe", lambda pcm: "find the video")
    heard = runner.sentence(iter(()), None, wait_for_more=lambda t: 1.0)
    assert heard.ended_at == 15.0  # right after the second piece, not the first or the waiting at the end


def test_replies_show_on_the_overlay_not_as_a_popup(tmp_path, monkeypatch):
    from vexo import runner
    from vexo.config import settings

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    popups = []
    monkeypatch.setattr(runner.desktop, "notify", popups.append)
    monkeypatch.setattr(status, "overlay_installed", lambda: True)
    monkeypatch.setitem(settings, "popups", False)
    runner.announce("Send it?")
    assert popups == [] and _read(tmp_path)["text"] == "Send it?"
    monkeypatch.setitem(settings, "popups", True)
    runner.announce("Done")
    assert popups == ["Done"]
    status.clear()


def test_reading_time_grows_with_the_text_and_a_question_waits_for_the_answer():
    from vexo import runner
    from vexo.config import settings

    assert runner.reading_time("Done") < runner.reading_time("one two three four five six seven eight nine ten") <= 12
    assert runner.reading_time("Send it?") == settings["ask_window"]

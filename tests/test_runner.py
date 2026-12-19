"""The listening loop: sentences, waiting for more, replies on screen, microphone recovery."""

import json
import time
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


class _Stop(BaseException):
    """Ends the endless listening loop in a test."""


def _wire(monkeypatch, tmp_path, heard):
    """Everything `_listen` touches replaced by fakes; `heard` are the sentences the microphone delivers."""
    from vexo import daemon, providers, wake

    seen = {"heard": [], "ready": [], "agent": None, "stops": 0}

    class FakeAgent:
        on_step = look = None

        def warm_up(self, notify):
            seen["warmed"] = True

    class FakeDaemon:
        def __init__(self, agent, **kwargs):
            seen["agent"], seen["kwargs"] = agent, kwargs

        def mode(self):
            return "sleeping"

        def is_open(self):
            return False

        def hear(self, text, owner, spoken_at, ended_at):
            seen["heard"].append((text, owner()))

        def stop_now(self):
            seen["stops"] += 1

        wake_now = stop_now

    pieces = iter(heard)

    def next_sentence(mic, is_speech, wait_for_more=None):
        try:
            return next(pieces)
        except StopIteration:
            raise _Stop from None

    monkeypatch.setattr(speech, "load", lambda: None)
    monkeypatch.setattr(audio, "speech_detector", lambda: None)
    monkeypatch.setattr(audio, "frames", lambda: iter([]))
    monkeypatch.setattr(providers, "create", lambda: FakeAgent())
    monkeypatch.setattr(daemon, "Daemon", FakeDaemon)
    monkeypatch.setattr(wake, "VOICE_FILE", tmp_path / "no-voice")  # nobody enrolled: a warning, no model load
    monkeypatch.setattr(wake, "is_owner", lambda pcm, follow_up, text: True)
    monkeypatch.setattr(runner, "announce", seen["ready"].append)
    monkeypatch.setattr(runner, "sentence", next_sentence)
    return seen


def test_the_loop_says_ready_then_hands_each_sentence_to_the_daemon(monkeypatch, tmp_path):
    pcm = np.zeros(16000, np.int16)
    seen = _wire(monkeypatch, tmp_path, [runner.Heard(pcm, "Hey Vexo, open the browser", 0.0, 1.0),
                                         runner.Heard(pcm, "", 2.0, 3.0)])  # silence: nothing to hand over
    with pytest.raises(_Stop):
        runner._listen(record=False)
    assert seen["warmed"] and seen["ready"] == ["Ready"]
    assert seen["heard"] == [("Hey Vexo, open the browser", True)]


def test_a_lost_microphone_is_reopened_and_the_loop_goes_on(monkeypatch, tmp_path):
    pcm = np.zeros(16000, np.int16)
    seen = _wire(monkeypatch, tmp_path, [runner.Heard(None, "", 0.0, 0.0), runner.Heard(pcm, "stop", 1.0, 2.0)])
    monkeypatch.setattr(runner.time, "sleep", lambda s: None)
    with pytest.raises(_Stop):
        runner._listen(record=False)
    assert seen["heard"] == [("stop", True)]


def test_the_stop_signal_reaches_the_daemon(monkeypatch, tmp_path):
    import signal

    seen = _wire(monkeypatch, tmp_path, [])
    old = signal.getsignal(signal.SIGUSR1), signal.getsignal(signal.SIGUSR2)
    try:
        with pytest.raises(_Stop):
            runner._listen(record=False)
        signal.raise_signal(signal.SIGUSR1)
        assert seen["stops"] == 1
    finally:
        signal.signal(signal.SIGUSR1, old[0])
        signal.signal(signal.SIGUSR2, old[1])


def test_one_bad_sentence_does_not_end_the_service(monkeypatch, tmp_path):
    """A crash in transcription, the voice check or a command used to end the process: now it is logged and listening goes on."""
    from vexo import daemon

    pcm = np.zeros(16000, np.int16)
    seen = _wire(monkeypatch, tmp_path, [runner.Heard(pcm, "boom", 0.0, 1.0), runner.Heard(pcm, "stop", 2.0, 3.0)])
    real_hear = daemon.Daemon.hear

    def hear(self, text, owner, spoken_at, ended_at):
        if text == "boom":
            raise RuntimeError("the voice model fell over")
        real_hear(self, text, owner, spoken_at, ended_at)

    monkeypatch.setattr(daemon.Daemon, "hear", hear)
    with pytest.raises(_Stop):
        runner._listen(record=False)
    assert seen["heard"] == [("stop", True)]


def test_a_failure_while_listening_is_survived_too(monkeypatch, tmp_path):
    pcm = np.zeros(16000, np.int16)
    seen = _wire(monkeypatch, tmp_path, [runner.Heard(pcm, "stop", 2.0, 3.0)])
    first = runner.sentence
    calls = []

    def flaky(mic, is_speech, wait_for_more=None):
        calls.append(1)
        if len(calls) == 1:
            raise OSError("pipewire hiccup")
        return first(mic, is_speech, wait_for_more)

    monkeypatch.setattr(runner, "sentence", flaky)
    with pytest.raises(_Stop):
        runner._listen(record=False)
    assert seen["heard"] == [("stop", True)]


def test_a_service_that_keeps_failing_stops_so_systemd_can_restart_it(monkeypatch, tmp_path):
    _wire(monkeypatch, tmp_path, [])

    def always_fails(mic, is_speech, wait_for_more=None):
        raise RuntimeError("broken for good")

    monkeypatch.setattr(runner, "sentence", always_fails)
    with pytest.raises(SystemExit, match="keeps failing"):
        runner._listen(record=False)


def _hear(monkeypatch, pieces):
    """pieces: (audio length, what it says alone, what the whole thing so far says)."""
    queue = iter([np.zeros(n, np.int16) for n, _, _ in pieces] + [None])
    monkeypatch.setattr(audio, "record_utterance", lambda *a, **k: next(queue))
    alone = {n: t for n, t, _ in pieces}
    joined = {sum(n for n, _, _ in pieces[:i + 1]): t for i, (_, _, t) in enumerate(pieces)}
    monkeypatch.setattr(speech, "transcribe", lambda pcm: joined.get(len(pcm)) or alone.get(len(pcm), ""))


def test_stop_said_after_a_half_sentence_cancels_it_instead_of_joining_it(monkeypatch):
    # a false wake: "Hey Vexo, search for ..." is cut, you say stop, and the AI used to get "search for stop"
    _hear(monkeypatch, [(16000, "Hey Vexo, search for", "Hey Vexo, search for"),
                        (8000, "Stop.", "Hey Vexo, search for stop")])
    pcm, text, *_ = runner.sentence(iter(()), None)
    assert text == "Stop." and len(pcm) == 8000


def test_a_short_continuation_that_is_not_stop_is_still_joined(monkeypatch):
    _hear(monkeypatch, [(16000, "Hey Vexo, search for", "Hey Vexo, search for"),
                        (8000, "cats", "Hey Vexo, search for cats")])
    assert runner.sentence(iter(()), None)[1] == "Hey Vexo, search for cats"


def test_a_long_continuation_is_never_checked_for_stop(monkeypatch):
    # three seconds of speech is a sentence, not a stop: no extra transcription
    calls = []
    _hear(monkeypatch, [(16000, "Hey Vexo, search for", "Hey Vexo, search for"),
                        (48000, "Stop.", "Hey Vexo, search for stop")])
    real = speech.transcribe
    monkeypatch.setattr(speech, "transcribe", lambda pcm: calls.append(len(pcm)) or real(pcm))
    assert runner.sentence(iter(()), None)[1] == "Hey Vexo, search for stop" and 48000 not in calls


@pytest.fixture
def started(monkeypatch, tmp_path):
    """run() with the listening loop and signal handlers replaced; records what it set up."""
    import signal

    from vexo import models

    seen = {"signals": {}, "listened": []}
    monkeypatch.setattr(models, "ensure", lambda *a: True)
    monkeypatch.setattr(runner, "_listen", lambda record: seen["listened"].append(record))
    monkeypatch.setattr(runner, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(signal, "signal", lambda sig, handler: seen["signals"].__setitem__(sig, handler))
    return seen


def test_run_stops_with_a_clear_message_when_the_models_are_missing(monkeypatch):
    from vexo import models

    monkeypatch.setattr(models, "ensure", lambda *a: False)
    with pytest.raises(SystemExit, match="the models are missing"):
        runner.run()


def test_run_listens_and_leaves_no_state_behind(started):
    runner.run(record=True)
    assert started["listened"] == [True]
    assert not status.state_file().exists() and not status.pid_file().exists()


def test_run_leaves_no_pid_behind_even_when_listening_crashes(started, monkeypatch):
    def crash(record):
        assert status.pid_file().exists()  # it was written before listening began
        raise RuntimeError("boom")

    monkeypatch.setattr(runner, "_listen", crash)
    with pytest.raises(RuntimeError, match="boom"):
        runner.run()
    assert not status.pid_file().exists()


def test_a_systemd_stop_exits_cleanly(started):
    import signal

    runner.run()
    with pytest.raises(SystemExit) as stopped:
        started["signals"][signal.SIGTERM](signal.SIGTERM, None)
    assert stopped.value.code == 0


def test_a_bad_config_line_is_warned_about_at_start(started, monkeypatch, caplog):
    from vexo import config

    monkeypatch.setattr(config, "problems", ["window must be a number"])
    with caplog.at_level("WARNING"):
        runner.run()
    assert "config: window must be a number" in caplog.text


def test_the_reply_carries_the_name_of_the_ai_that_is_working(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    status.write("working", 0, "Claude")
    runner.announce("Opened Files.")
    assert _read(tmp_path)["text_by"] == "Claude"
    status.write("sleeping")
    runner.announce("Ready")
    assert _read(tmp_path)["text_by"] == ""


def test_a_command_vexo_ran_itself_is_shown_as_vexos(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    runner.tell("Float window")
    shown = _read(tmp_path)
    assert shown["text"] == "Float window" and shown["text_by"] == "Vexo"
    assert shown["text_until"] - time.time() <= runner.TELL_SECONDS


def test_the_overlay_names_the_provider_in_use(monkeypatch):
    from vexo import providers

    monkeypatch.setitem(settings, "provider", "claude")
    assert providers.label() == "Claude"
    monkeypatch.setitem(settings, "provider", "ollama")
    assert providers.label() == "Ollama"
    monkeypatch.setitem(settings, "provider", "openrouter")
    assert providers.label() == "OpenRouter"

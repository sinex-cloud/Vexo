"""Problems found in the first real sessions."""

import io
import time
import types
import wave

import numpy as np
import pytest
from test_daemon import Rig

from vexo import audio, cli, desktop, fastlane, runner, speech, tools, wake
from vexo.config import settings

# --- Whisper invents text from noise -------------------------------------------------

@pytest.mark.parametrize("noise", [
    "Vexo, workspace, scroll", "Vexo, workspace, scroll.", "Eh...", "Hmm.", "Okay, good.", "Good.",
    "Mm-hmm.", "Okay, cool.",
])
def test_more_noise_inventions_are_dropped(noise):
    assert speech.clean(noise) == ""


def test_real_commands_with_the_same_words_survive():
    assert speech.clean("Scroll down.") == "Scroll down."
    assert speech.clean("Go to workspace two.") == "Go to workspace two."


# --- sentences cut in the middle -----------------------------------------------------

@pytest.mark.parametrize("text", [
    "now open the", "to go back to", "search for", "Search for the...", "Then you use...",
    "Remove colon and replace it with...", "Hey Vexo,",
])
def test_unfinished(text):
    assert speech.unfinished(text)


@pytest.mark.parametrize("text", ["close this", "Scroll down.", "Open the browser", "click on that", "turn it on", ""])
def test_finished(text):
    assert not speech.unfinished(text)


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


# --- voice check ---------------------------------------------------------------------

def test_follow_ups_use_the_softer_voice_check(tmp_path, monkeypatch):
    monkeypatch.setattr(wake, "VOICE_FILE", tmp_path / "voice.npy")
    np.save(wake.VOICE_FILE, np.array([1.0, 0.0]))
    monkeypatch.setitem(wake.settings, "speaker_threshold", 0.4)
    monkeypatch.setitem(wake.settings, "follow_up_threshold", 0.3)
    monkeypatch.setattr(wake, "embed", lambda _: np.array([0.35, np.sqrt(1 - 0.35**2)]))
    pcm = np.zeros(16000, np.int16)
    assert not wake.is_owner(pcm) and wake.is_owner(pcm, follow_up=True)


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


def test_daemon_asks_for_the_soft_check_only_inside_the_window():
    asked = []
    r = Rig()
    owner = lambda follow_up=False: asked.append(follow_up) or True
    r.daemon.hear("Hey Vexo, close this", owner)  # wakes it
    r.now = 3
    r.daemon.hear("close this", owner)  # follow-up
    r.now = 40
    r.daemon.hear("Hey Vexo, close this", owner)  # window over
    assert asked == [False, True, False]


# --- speed is visible ----------------------------------------------------------------

def test_claude_time_is_logged(capsys):
    r = Rig(handled=False)
    r.agent.ask = lambda text: setattr(r, "now", r.now + 3.2) or "done"
    r.hear("Hey Vexo, reply to Sam")
    assert "3.2s" in capsys.readouterr().err


# --- common commands that no longer need Claude --------------------------------------

@pytest.mark.parametrize("said,keys", [
    ("go back", "alt+Left"), ("Go back to the previous page.", "alt+Left"), ("back", "alt+Left"),
    ("go forward", "alt+Right"),
    ("open a new tab", "ctrl+t"), ("new tab", "ctrl+t"),
    ("close this tab", "ctrl+w"), ("close the tab", "ctrl+w"), ("close tab", "ctrl+w"),
    ("next tab", "ctrl+Page_Down"), ("go to the previous tab", "ctrl+Page_Up"),
    ("reload", "F5"), ("refresh the page", "F5"),
])
def test_browser_shortcuts_are_fast_commands(said, keys):
    assert fastlane.match(said) == fastlane.Action("browser", keys)


def test_existing_commands_still_win():
    assert fastlane.match("go back to workspace 1") == fastlane.Action("workspace", "1")
    assert fastlane.match("close this") == fastlane.Action("close")
    assert fastlane.match("open the browser") == fastlane.Action("open", "browser")


# --- Claude sees what its action did -------------------------------------------------

@pytest.mark.parametrize("call", [
    lambda: tools.click(1, 2), lambda: tools.scroll("down"), lambda: tools.type_text("hi"),
    lambda: tools.press_keys("Return"),
])
def test_action_tools_return_the_screen(call, monkeypatch):
    for name in ("click", "scroll_window", "type_text", "press"):
        monkeypatch.setattr(desktop, name, lambda *a, **k: None)
    monkeypatch.setattr(desktop, "screenshot", lambda: b"jpeg")
    monkeypatch.setattr(tools.time, "sleep", lambda s: None)
    done, picture = call()
    assert isinstance(done, str) and picture.data == b"jpeg"


# --- found by the independent review -------------------------------------------------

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


def test_only_speech_meant_for_vexo_is_joined():
    r = Rig()
    assert not r.daemon.is_open()
    r.hear("Hey Vexo, scroll down")
    assert r.daemon.is_open()
    r.now = 30
    assert not r.daemon.is_open()


def test_answers_to_a_question_get_the_strict_voice_check():
    asked = []
    r = Rig("Send it?")
    owner = lambda follow_up=False: asked.append(follow_up) or True
    r.daemon.hear("Hey Vexo, reply to Sam", owner)
    r.now = 2
    r.daemon.hear("yes", owner)
    assert asked == [False, False]


@pytest.mark.parametrize("word", ["Alright.", "All right.", "Perfect."])
def test_confirmation_words_are_not_filtered(word):
    assert speech.clean(word) == word


@pytest.mark.parametrize("text", ["what are you looking at", "what is this", "what is it"])
def test_questions_ending_in_ordinary_words_are_finished(text):
    assert not speech.unfinished(text)


def test_microphone_is_read_ahead_so_transcribing_loses_nothing(monkeypatch):
    stdout = io.BytesIO(bytes(audio.FRAME * 2 * 5))
    proc = types.SimpleNamespace(stdout=stdout, kill=lambda: None, wait=lambda: None)
    monkeypatch.setattr(audio.subprocess, "Popen", lambda *a, **k: proc)
    mic = audio.frames()
    next(mic)
    time.sleep(0.2)  # the consumer is busy; the reader must keep going
    assert stdout.tell() == audio.FRAME * 2 * 5
    assert len(list(mic)) == 4


@pytest.mark.parametrize("window,pressed", [("chromium", True), ("brave-browser", True), ("com.mitchellh.ghostty", False)])
def test_browser_shortcuts_only_go_to_browsers(window, pressed, monkeypatch):
    sent = []
    monkeypatch.setattr(desktop, "active_class", lambda: window)
    monkeypatch.setattr(desktop, "press", sent.append)
    assert fastlane.execute(fastlane.Action("browser", "ctrl+w")) is pressed
    assert sent == (["ctrl+w"] if pressed else [])


# --- opt-in recording, so settings can be judged on the owner's real voice -----------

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


def test_run_records_only_when_asked(monkeypatch):
    seen = []
    monkeypatch.setattr(runner, "run", lambda record=False: seen.append(record))
    cli.main(["run"])
    cli.main(["run", "--record"])
    assert seen == [False, True]

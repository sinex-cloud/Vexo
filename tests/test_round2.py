"""Second real session: long sentences, waking again and again, slow closing."""

import types

import numpy as np
import pytest
from test_daemon import Rig

from vexo import audio, desktop, fastlane, runner, speech, wake
from vexo.apps import App
from vexo.config import settings

# --- "Vexo" alone wakes it too -------------------------------------------------------

@pytest.mark.parametrize("text,command", [
    ("Vexo, scroll down", "scroll down"), ("Vexo scroll down", "scroll down"),
    ("Vex, open browser", "open browser"), ("vexa go back", "go back"),
    ("Hey Vexo, close this.", "close this."), ("Vexo.", ""),
])
def test_vexo_without_hey(text, command):
    assert wake.strip_wake(text) == command


@pytest.mark.parametrize("text", [
    "A veto would stop it.", "vector graphics", "next tab", "Texas is big", "I like vexo", "vexing problem",
])
def test_other_speech_still_does_not_wake(text):
    assert wake.strip_wake(text) is None


def test_the_name_alone_is_kept_so_it_can_wake_vexo():
    # Whisper can invent the name from noise, but only your voice gets past the voice check
    assert speech.clean("Vexo.") == "Vexo." and speech.clean("vexo") == "vexo"
    assert speech.clean("Vexo, workspace, scroll") == ""  # its repeated hotwords are still dropped


def test_saying_just_vexo_wakes_it():
    r = Rig()
    r.hear("Vexo.")
    assert r.daemon.is_open() and r.log == ["Listening"]


# --- waiting for the rest of a long sentence -----------------------------------------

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


# --- it says when it stops listening, and stays awake longer -------------------------

def test_it_says_when_it_goes_to_sleep():
    r = Rig()
    r.hear("Hey Vexo, close this")
    timer = r.timers[-1]
    assert timer.seconds == settings["window"] and not any(n.startswith("Sleeping") for n in r.log)
    r.now = timer.seconds + 1
    timer.action()
    assert r.log[-1].startswith("Sleeping")


def test_it_does_not_say_sleeping_while_still_awake_or_working():
    jobs = []
    r = Rig(submit=jobs.append, handled=False)
    r.hear("Hey Vexo, reply to Sam")  # Claude is working
    r.now = 100
    r.timers[-1].action()
    assert not any(n.startswith("Sleeping") for n in r.log)
    jobs.pop()()  # Claude answers: awake again, old timer replaced
    assert r.timers[-2].cancelled
    r.now = 105
    r.timers[-1].action()  # not yet over
    assert not any(n.startswith("Sleeping") for n in r.log)


def test_stop_cancels_the_sleep_message():
    r = Rig()
    r.hear("Hey Vexo, close this")
    r.hear("stop")
    assert r.timers[-1].cancelled


def test_awake_for_longer_by_default():
    assert settings["window"] >= 20


# --- closing an app by name without Claude -------------------------------------------

@pytest.mark.parametrize("said,action", [
    ("close the browser", fastlane.Action("close_app", "browser")),
    ("Close Chromium.", fastlane.Action("close_app", "chromium")),
    ("close that tab", fastlane.Action("browser", "ctrl+w")),
    ("close this", fastlane.Action("close")),
    ("close the tab", fastlane.Action("browser", "ctrl+w")),
])
def test_close_commands(said, action):
    assert fastlane.match(said) == action


def test_unknown_app_goes_to_claude(monkeypatch):
    monkeypatch.setattr(desktop, "close_app", lambda name: False)
    assert fastlane.execute(fastlane.Action("close_app", "it")) is False


def test_close_app_closes_the_most_recent_window_of_that_app(monkeypatch):
    done = []
    monkeypatch.setattr(desktop, "list_apps", lambda: [App("Chromium", "chromium.desktop")])
    monkeypatch.setattr(desktop, "windows", lambda: [
        {"class": "chromium", "address": "0xaa", "focusHistoryID": 3},
        {"class": "chromium", "address": "0xbb", "focusHistoryID": 1},
        {"class": "ghostty", "address": "0xcc", "focusHistoryID": 0},
    ])
    monkeypatch.setattr(desktop, "focus_window", lambda a: done.append(("focus", a)))
    monkeypatch.setattr(desktop, "close_window", lambda: done.append("close"))
    assert desktop.close_app("chromium") is True
    assert done == [("focus", "0xbb"), "close"]


def test_close_app_that_is_not_open_is_not_handled(monkeypatch):
    monkeypatch.setattr(desktop, "list_apps", lambda: [App("Chromium", "chromium.desktop")])
    monkeypatch.setattr(desktop, "windows", lambda: [])
    monkeypatch.setattr(desktop, "close_window", lambda: pytest.fail("closed something"))
    assert desktop.close_app("chromium") is False


# --- searching the web from a new tab ------------------------------------------------

@pytest.mark.parametrize("said,action", [
    ("open a new tab and search for child mode", fastlane.Action("search_tab", "child mode")),
    ("New tab and search Kernel Hunter.", fastlane.Action("search_tab", "Kernel Hunter")),
    ("Google Kernel Hunter.", fastlane.Action("search", "Kernel Hunter")),
    ("search for cats", None),  # may mean "search this site": Claude decides
    ("Google", None),
])
def test_web_search(said, action):
    assert fastlane.match(said) == action


def test_search_types_into_the_address_bar(monkeypatch):
    calls = []
    monkeypatch.setattr(desktop, "press", lambda k: calls.append(("press", k)))
    monkeypatch.setattr(desktop, "type_text", lambda t: calls.append(("type", t)))
    monkeypatch.setattr(desktop.time, "sleep", lambda s: None)
    desktop.search("child mode", new_tab=True)
    desktop.search("cats")
    assert calls == [("press", "ctrl+t"), ("type", "child mode"), ("press", "Return"),
                     ("press", "ctrl+l"), ("type", "cats"), ("press", "Return")]


@pytest.mark.parametrize("window,done", [("chromium", True), ("com.mitchellh.ghostty", False)])
def test_search_only_in_a_browser(window, done, monkeypatch):
    ran = []
    monkeypatch.setattr(desktop, "active_class", lambda: window)
    monkeypatch.setattr(desktop, "search", lambda text, new_tab=False: ran.append((text, new_tab)))
    assert fastlane.execute(fastlane.Action("search_tab", "cats")) is done
    assert ran == ([("cats", True)] if done else [])


# --- quiet microphone ----------------------------------------------------------------

def test_quiet_speech_is_brought_up_before_whisper_hears_it():
    quiet = np.full(16000, 300, np.int16)  # peak about -40 dBFS
    x = speech.prepare(quiet)
    assert x.dtype == np.float32 and 0.85 < np.abs(x).max() <= 0.9001


def test_loud_speech_is_not_changed_and_silence_is_not_blown_up():
    loud = np.full(16000, 20000, np.int16)
    assert np.allclose(speech.prepare(loud), loud / 32768)
    hiss = np.full(16000, 3, np.int16)  # nothing said: do not amplify the noise floor to full scale
    assert np.abs(speech.prepare(hiss)).max() < 0.05


def test_level_is_shown_next_to_the_voice_score(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(wake, "VOICE_FILE", tmp_path / "voice.npy")
    np.save(wake.VOICE_FILE, np.array([1.0, 0.0]))
    monkeypatch.setattr(wake, "embed", lambda _: np.array([1.0, 0.0]))
    wake.is_owner(np.full(16000, 3277, np.int16))  # 10% of full scale = -20 dBFS
    assert "-20 dB" in capsys.readouterr().err


# --- "workspace" misheard as something that sounds like it ---------------------------

@pytest.mark.parametrize("said,n", [
    ("Go back to our station 2.", "2"), ("go to oxidation 1", "1"), ("our station three", "3"),
    ("switch to walk station 4", "4"),
])
def test_misheard_workspace_before_a_number(said, n):
    assert fastlane.match(said) == fastlane.Action("workspace", n)


@pytest.mark.parametrize("said", ["go to page 3", "go to chapter 2", "oxidation 1", "volume 5", "go to vocation"])
def test_other_things_with_a_number_are_not_workspaces(said):
    assert fastlane.match(said) is None


def test_clipping_is_called_out_in_the_log(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(wake, "VOICE_FILE", tmp_path / "voice.npy")
    np.save(wake.VOICE_FILE, np.array([1.0, 0.0]))
    monkeypatch.setattr(wake, "embed", lambda _: np.array([1.0, 0.0]))
    loud = np.full(16000, 32767, np.int16)  # every sample at full scale
    wake.is_owner(loud)
    assert "too loud" in capsys.readouterr().err
    wake.is_owner(np.full(16000, 3000, np.int16))
    assert "too loud" not in capsys.readouterr().err


# --- how long after you stopped talking does it act? ---------------------------------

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


def test_fast_command_logs_time_since_you_stopped(capsys):
    r = Rig()
    r.now = 5.0
    r.daemon.hear("Hey Vexo, close this", lambda follow_up=False: True, 3.0, ended_at=3.5)
    assert "1.5s after you stopped" in capsys.readouterr().err


def test_claude_reply_logs_time_since_you_stopped(capsys):
    r = Rig(handled=False)
    r.agent.ask = lambda text: setattr(r, "now", r.now + 3.2) or "done"
    r.now = 10.0
    r.daemon.hear("Hey Vexo, find the video", lambda follow_up=False: True, 8.0, ended_at=8.5)
    assert "4.7s since you stopped" in capsys.readouterr().err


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


# --- why was I not heard? ------------------------------------------------------------

def test_speech_without_the_wake_phrase_is_shown_when_recording(capsys):
    r = Rig()
    r.daemon.verbose = True
    r.hear("hey necks open the browser")
    assert "not for me: 'hey necks open the browser'" in capsys.readouterr().err


def test_it_stays_quiet_otherwise(capsys):
    r = Rig()
    r.hear("hey necks open the browser")
    assert capsys.readouterr().err == ""


# --- found in the third real session -------------------------------------------------

def test_a_short_name_is_not_guessed_when_several_apps_have_it():
    from vexo.apps import match_app

    apps = [App("Visual Studio Code", "vscode.desktop"), App("Claude Code", "claude.desktop"),
            App("Codex", "codex.desktop"), App("LibreOffice Writer", "writer.desktop")]
    assert match_app("code", apps, cutoff=0.8) is None  # was Codex
    assert match_app("codex", apps, cutoff=0.8).name == "Codex"
    assert match_app("studio", apps, cutoff=0.8).name == "Visual Studio Code"
    assert match_app("writer", apps, cutoff=0.8).name == "LibreOffice Writer"


@pytest.mark.parametrize("said,action", [
    ("close this browser", fastlane.Action("close_app", "browser")),
    ("Now close the entire browser", fastlane.Action("close_app", "browser")),
    ("close that whole browser", fastlane.Action("close_app", "browser")),
    ("close the tab as well", fastlane.Action("browser", "ctrl+w")),
    ("go back to workstation 2 please", fastlane.Action("workspace", "2")),
    ("go back to workstation 2 too", fastlane.Action("workspace", "2")),
])
def test_more_ways_to_say_the_same(said, action):
    assert fastlane.match(said) == action


@pytest.mark.parametrize("reply,asks", [
    ("Send it?", True), ("Close it without saving?", True), ("Send it? (yes/no)", True),
    ('Copilot replied: "Hello! What are we working on?" It used the MAI model.', False),
    ("Done. Anything else?", True), ("I closed it.", False),
])
def test_only_a_reply_that_ends_in_a_question_waits_for_an_answer(reply, asks):
    from vexo.daemon import is_question

    assert is_question(reply) is asks


# --- the GPU keeps drawing power while it only waits ---------------------------------

def _supply(root, name, kind, online):
    d = root / name
    d.mkdir()
    (d / "type").write_text(kind + "\n")
    if online is not None:
        (d / "online").write_text(f"{online}\n")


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


# --- vexo mic: check the microphone level without guessing ---------------------------

@pytest.mark.parametrize("samples,verdict", [
    (np.full(16000, 32767, np.int16), "too loud"),
    (np.full(16000, 24000, np.int16), "too loud"),  # -2.7 dB peak: no room left
    (np.full(16000, 6000, np.int16), "good"),  # -15 dB
    (np.full(16000, 800, np.int16), "too quiet"),  # -32 dB
])
def test_mic_verdict(samples, verdict):
    assert audio.mic_verdict(samples).startswith(verdict)


def test_again_and_now_at_the_end_are_ignored():
    assert fastlane.match("open the browser again") == fastlane.Action("open", "browser")
    assert fastlane.match("scroll down again") == fastlane.Action("scroll", "down")


# --- popups only for what matters -----------------------------------------------------

def test_heard_commands_and_state_changes_are_not_popups():
    r = Rig()
    r.hear("Hey Vexo")  # Listening
    r.hear("close this")
    r.hear("Hey Vexo, stop listening")
    assert r.notes == [] and "close this" in r.log and "Not listening" in r.log


def test_replies_and_errors_are_popups():
    r = Rig("Closed the tab.", handled=False)
    r.hear("Hey Vexo, close that thing")
    assert r.notes == ["Closed the tab."]


def test_heard_text_can_be_a_popup_when_asked_for(monkeypatch):
    monkeypatch.setitem(settings, "show_heard", True)
    r = Rig()
    r.hear("Hey Vexo, close this")
    assert r.notes == ["close this"]


def test_popups_carry_the_logo(monkeypatch):
    calls = []
    monkeypatch.setattr(desktop, "_run", lambda argv, **kw: calls.append(argv))
    desktop.notify("hi")
    icon = calls[0][calls[0].index("-i") + 1]
    assert icon.endswith("vexo.svg") and desktop.ICON.exists()


# --- "stop" and its synonyms put it to sleep, even with a weak voice match -------

import pytest as _pytest
from test_daemon import Rig as _Rig

from vexo import fastlane as _fl


@_pytest.mark.parametrize("said", [
    "Go to sleep.", "sleep", "That's all.", "That's it", "Never mind.", "Nevermind", "Cancel", "That's enough.",
    "Thanks.", "Thank you.", "Thank you, Vexo.", "Goodbye", "Bye", "Okay, stop.", "Stop, Vexo.", "Be quiet",
])
def test_ways_to_say_stop(said):
    assert _fl.match(said) == _fl.Action("stop")


@_pytest.mark.parametrize("said", ["Thanks for the update on Sam", "Sleep mode settings", "Cancel the order and email Sam"])
def test_longer_sentences_are_not_stop(said):
    assert _fl.match(said) is None


def test_stop_works_when_the_voice_match_is_weak_and_it_sleeps_at_once():
    r = _Rig()
    r.hear("Hey Vexo, close this")
    r.daemon.hear("Stop!", lambda follow_up=False: False, spoken_at=r.now)  # the voice check says "not you"
    assert r.daemon.mode() == "sleeping"


def test_other_speech_with_a_weak_voice_match_is_still_ignored():
    r = _Rig()
    r.hear("Hey Vexo, close this")
    r.ran.clear()
    r.daemon.hear("close the browser", lambda follow_up=False: False, spoken_at=r.now)
    assert r.ran == [] and r.daemon.mode() == "listening"


# --- chatter while a question waits ------------------------------------------------

def _asking(reply="Send it?"):
    jobs = []
    r = _Rig(reply, handled=False, submit=jobs.append)
    r.hear("Hey Vexo, reply to Sam")
    jobs.pop()()  # Claude answers with the question
    return r, jobs


def test_claude_saying_ignore_shows_nothing_and_the_question_stays_open():
    r, jobs = _asking()
    r.agent.reply = "IGNORE"
    r.notes.clear()
    r.hear("so anyway my brother said")
    jobs.pop()()
    assert r.notes == [] and r.daemon.pending and r.daemon.mode() == "asking"


def test_a_long_sentence_is_not_an_answer_but_yes_is():
    r, jobs = _asking()
    r.agent.log.clear()
    r.hear("so I was telling him about the game we watched yesterday evening")
    assert r.agent.log == [] and not jobs
    r.hear("yes")
    assert len(jobs) == 1


def test_a_long_sentence_with_the_wake_phrase_is_still_heard():
    r, jobs = _asking()
    r.hear("Hey Vexo, actually send it to Sam and also copy Lea on the email please")
    assert len(jobs) == 1


def test_the_wait_for_an_answer_is_shorter_than_the_normal_window():
    r, _ = _asking()
    assert r.daemon.open_until == r.now + 10
    r2 = _Rig("done", handled=False, submit=lambda f: f())
    r2.hear("Hey Vexo, find the video")
    assert r2.daemon.open_until == r2.now + 20


# --- steering: a new request while Claude works replaces the old one ----------------

def test_a_new_request_while_working_replaces_the_old_one():
    jobs = []
    r = _Rig("Opened it", handled=False, submit=jobs.append)
    r.hear("Hey Vexo, open the chess site")
    r.hear("Hey Vexo, no, open the other one")
    assert r.agent.log == ["<stop>"] and len(jobs) == 2  # the old process is killed
    old, new = jobs
    new()  # the new request answers
    assert 'open the chess site' in r.agent.log[1] and 'open the other one' in r.agent.log[1]
    assert r.notes == ["Opened it"] and r.daemon.mode() == "listening"
    r.notes.clear()
    old()  # the cancelled one finishes late: nothing shown, nothing changed
    assert r.notes == [] and not r.daemon.busy


def test_a_cancelled_request_finishing_late_does_not_end_the_new_one():
    jobs = []
    r = _Rig("done", handled=False, submit=jobs.append)
    r.hear("Hey Vexo, open the chess site")
    r.hear("Hey Vexo, open the other one")
    jobs[0]()  # old finishes first
    assert r.daemon.busy and r.daemon.mode() == "working"  # still working on the new one


def test_stop_while_working_sleeps_at_once_and_the_late_answer_is_silent():
    jobs = []
    r = _Rig("done", handled=False, submit=jobs.append)
    r.hear("Hey Vexo, open the chess site")
    r.hear("stop")
    assert r.daemon.mode() == "sleeping"
    jobs.pop()()
    assert r.notes == [] and r.daemon.mode() == "sleeping"

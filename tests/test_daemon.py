"""The Daemon: waking, sleeping, voice checks, timing logs and what is shown."""

import pytest
from helpers import DaemonRig, FakeAgent, FakeTimer

from vexo.config import settings
from vexo.daemon import AgentError, Daemon


def test_speech_without_the_phrase_is_ignored():
    r = DaemonRig()
    r.hear("close this")
    r.hear("reply to Sam")
    assert r.ran == [] and r.agent.log == [] and r.notes == []


def test_fast_command_skips_claude_and_opens_the_window():
    r = DaemonRig()
    r.hear("Hey Vexo, close this.")
    r.now = 7
    r.hear("fullscreen")
    r.now = 30
    r.hear("close this")
    assert r.ran == ["close", "fullscreen"] and r.agent.log == []


def test_wrong_voice_is_ignored():
    r = DaemonRig()
    r.hear("Hey Vexo, close this", owner=False)
    assert r.ran == []


def test_other_text_and_unhandled_go_to_claude():
    r = DaemonRig(handled=False)
    r.hear("Hey Vexo, reply to Sam")
    r.hear("open notes for Sam")
    assert r.agent.log == ["reply to Sam", "open notes for Sam"]


def test_while_busy_only_stop_works_even_without_the_phrase():
    jobs = []
    r = DaemonRig(submit=jobs.append)
    r.hear("Hey Vexo, reply to Sam")
    r.hear("close this")
    r.hear("stop")
    assert r.ran == [] and r.agent.log == ["<stop>"]


def test_mute_and_unmute():
    r = DaemonRig()
    r.hear("Hey Vexo, stop listening")
    r.hear("Hey Vexo, close this")
    assert r.ran == [] and r.daemon.muted
    r.hear("Hey Vexo, start listening")
    r.hear("close this")
    assert r.ran == ["close"]


@pytest.mark.parametrize("delay,answered", [(5, True), (30, False)])
def test_question_is_cancelled_when_not_answered_in_time(delay, answered):
    r = DaemonRig("Send this?")
    r.hear("Hey Vexo, reply to Sam")
    r.now = delay
    r.hear("yes")
    assert ("yes" in r.agent.log) == answered
    assert ("<reset>" in r.agent.log) != answered


def test_claude_error_shows_popup_and_fast_commands_still_work():
    r = DaemonRig(AgentError("limit reached"))
    r.hear("Hey Vexo, reply to Sam")
    r.hear("close this")
    assert any("unavailable" in n for n in r.notes) and r.ran == ["close"]


def test_failing_command_shows_popup():
    def boom(action):
        raise RuntimeError("hyprctl: no")

    notes = []
    d = Daemon(FakeAgent(), execute=boom, notify=notes.append, submit=lambda f: f(), timer=FakeTimer)
    d.hear("Hey Vexo, close this", lambda follow_up=False: True)
    assert any("failed" in n for n in notes)


def test_daemon_asks_for_the_soft_check_only_inside_the_window():
    asked = []
    r = DaemonRig()
    owner = lambda follow_up=False: asked.append(follow_up) or True
    r.daemon.hear("Hey Vexo, close this", owner)  # wakes it
    r.now = 3
    r.daemon.hear("close this", owner)  # follow-up
    r.now = 40
    r.daemon.hear("Hey Vexo, close this", owner)  # window over
    assert asked == [False, True, False]


def test_claude_time_is_logged(capsys):
    r = DaemonRig(handled=False)
    r.agent.ask = lambda text: setattr(r, "now", r.now + 3.2) or "done"
    r.hear("Hey Vexo, reply to Sam")
    assert "3.2s" in capsys.readouterr().err


def test_only_speech_meant_for_vexo_is_joined():
    r = DaemonRig()
    assert not r.daemon.is_open()
    r.hear("Hey Vexo, scroll down")
    assert r.daemon.is_open()
    r.now = 30
    assert not r.daemon.is_open()


def test_follow_ups_need_the_owners_voice():
    r = DaemonRig()
    r.hear("Hey Vexo, close this")
    r.hear("close this", owner=False)
    r.hear("reply to Sam", owner=False)
    assert r.ran == ["close"] and r.agent.log == []


def test_addressed_fast_commands_work_while_claude_is_busy():
    jobs = []
    r = DaemonRig(submit=jobs.append)
    r.hear("Hey Vexo, reply to Sam")
    r.hear("Hey Vexo, volume down")
    assert r.ran == ["volume"] and len(jobs) == 1  # a fast command does not cancel Claude


def test_saying_just_hey_vexo_wakes_it_and_the_name_alone_does_not():
    r = DaemonRig()
    r.hear("Vexo.")
    assert not r.daemon.is_open() and r.log == []
    r.hear("Hey Vexo.")
    assert r.daemon.is_open() and r.log == ["Listening"]


def test_it_says_when_it_goes_to_sleep():
    r = DaemonRig()
    r.hear("Hey Vexo, close this")
    timer = r.timers[-1]
    assert timer.seconds == settings["window"] and not any(n.startswith("Sleeping") for n in r.log)
    r.now = timer.seconds + 1
    timer.action()
    assert r.log[-1].startswith("Sleeping")


def test_it_does_not_say_sleeping_while_still_awake_or_working():
    jobs = []
    r = DaemonRig(submit=jobs.append, handled=False)
    r.hear("Hey Vexo, reply to Sam")  # Claude is working
    r.now = 100
    r.timers[-1].action()
    assert not any(n.startswith("Sleeping") for n in r.log)
    jobs.pop()()  # Claude answers: awake again, old timer replaced
    assert r.timers[-2].cancelled
    r.now = 105
    r.timers[-1].action()  # not yet over
    assert not any(n.startswith("Sleeping") for n in r.log)


def test_awake_for_longer_by_default():
    assert settings["window"] >= 20


def test_fast_command_logs_time_since_you_stopped(capsys):
    r = DaemonRig()
    r.now = 5.0
    r.daemon.hear("Hey Vexo, close this", lambda follow_up=False: True, 3.0, ended_at=3.5)
    assert "1.5s after you stopped" in capsys.readouterr().err


def test_claude_reply_logs_time_since_you_stopped(capsys):
    r = DaemonRig(handled=False)
    r.agent.ask = lambda text: setattr(r, "now", r.now + 3.2) or "done"
    r.now = 10.0
    r.daemon.hear("Hey Vexo, find the video", lambda follow_up=False: True, 8.0, ended_at=8.5)
    assert "4.7s since you stopped" in capsys.readouterr().err


def test_speech_without_the_wake_phrase_is_shown_when_recording(capsys):
    r = DaemonRig()
    r.daemon.verbose = True
    r.hear("hey necks open the browser")
    assert "not for me: 'hey necks open the browser'" in capsys.readouterr().err


def test_it_stays_quiet_otherwise(capsys):
    r = DaemonRig()
    r.hear("hey necks open the browser")
    assert capsys.readouterr().err == ""


def test_heard_commands_and_state_changes_are_not_popups():
    r = DaemonRig()
    r.hear("Hey Vexo")  # Listening
    r.hear("close this")
    r.hear("Hey Vexo, stop listening")
    assert r.notes == [] and "close this" in r.log and "Not listening" in r.log


def test_replies_and_errors_are_popups():
    r = DaemonRig("Closed the tab.", handled=False)
    r.hear("Hey Vexo, close that thing")
    assert r.notes == ["Closed the tab."]


def test_heard_text_can_be_a_popup_when_asked_for(monkeypatch):
    monkeypatch.setitem(settings, "show_heard", True)
    r = DaemonRig()
    r.hear("Hey Vexo, close this")
    assert r.notes == ["close this"]


def test_the_wake_shortcut_listens_without_the_wake_phrase():
    r = DaemonRig()
    r.hear("open the browser")
    assert r.ran == []  # asleep: no wake phrase, ignored
    r.daemon.wake_now()
    assert r.daemon.mode() == "listening"
    r.hear("workspace two")
    assert len(r.ran) == 1  # now it runs, with no wake phrase


def test_the_wake_shortcut_does_not_unmute():
    r = DaemonRig()
    r.hear("Hey Vexo, stop listening")
    r.daemon.wake_now()
    assert r.daemon.mode() == "muted"


def test_a_local_answer_is_shown_without_calling_the_ai():
    notes = []
    d = Daemon(FakeAgent(), execute=lambda a: "It is 09:41.", notify=notes.append, submit=lambda f: f(), timer=FakeTimer)
    d.hear("Hey Vexo, what time is it", owner=lambda follow_up: True)
    assert notes == ["It is 09:41."]


def test_a_sentence_of_fast_commands_runs_without_the_ai():
    r = DaemonRig()
    r.hear("Hey Vexo, open the terminal and go to workspace 3")
    assert r.ran == ["open", "workspace"] and r.agent.log == []


def test_a_compound_hands_the_rest_to_the_ai_when_a_step_fails():
    ran = []

    def execute(action):
        ran.append(action.name)
        return action.name != "workspace"  # the second step fails

    agent = FakeAgent()
    d = Daemon(agent, execute=execute, notify=lambda m: None, submit=lambda f: f(), timer=FakeTimer)
    d.hear("Hey Vexo, open the terminal and go to workspace 3 and fullscreen", owner=lambda follow_up=False: True)
    assert ran == ["open", "workspace"]
    assert agent.log == ["go to workspace 3 and fullscreen (Vexo already did: open the terminal.)"]


def test_a_compound_that_raises_is_reported_and_stops():
    notes = []

    def execute(action):
        raise RuntimeError("boom")

    agent = FakeAgent()
    d = Daemon(agent, execute=execute, notify=notes.append, submit=lambda f: f(), timer=FakeTimer)
    d.hear("Hey Vexo, workspace 1 and workspace 2", owner=lambda follow_up=False: True)
    assert notes == ["That failed: boom"] and agent.log == []


def _chain_rig(order, **kwargs):
    """A Daemon whose commands and window watching write into one list, so the order can be checked."""
    def execute(action):
        order.append(action.name)
        return True

    def watch():
        order.append("watch")
        return lambda: order.append("wait")

    return Daemon(FakeAgent(), execute=execute, notify=lambda m: None, submit=lambda f: f(), timer=FakeTimer,
                  watch_windows=watch, **kwargs)


def test_a_chain_waits_for_the_window_an_open_made_before_the_next_step():
    order = []
    d = _chain_rig(order)
    d.hear("Hey Vexo, open YouTube, then close the browser", owner=lambda follow_up=False: True)
    assert order == ["watch", "open", "wait", "close_app"]


def test_a_chain_does_not_wait_after_its_last_step():
    order = []
    d = _chain_rig(order)
    d.hear("Hey Vexo, workspace 2 and then open the browser", owner=lambda follow_up=False: True)
    assert order == ["workspace", "open"]  # nothing follows the open, so nothing to wait for


def test_a_step_that_is_not_an_open_never_waits():
    order = []
    d = _chain_rig(order)
    d.hear("Hey Vexo, workspace 2 and then fullscreen", owner=lambda follow_up=False: True)
    assert order == ["workspace", "fullscreen"]


def test_the_ai_gets_only_what_is_left_after_the_fast_start():
    order = []
    d = _chain_rig(order)
    d.hear("Hey Vexo, open YouTube and play lofi", owner=lambda follow_up=False: True)
    assert order == ["watch", "open", "wait"]  # it waited for the page, then the AI got the rest
    assert d.agent.log == ["play lofi (Vexo already did: open YouTube.)"]


def test_a_sentence_that_starts_with_the_ai_goes_whole_to_the_ai():
    order = []
    d = _chain_rig(order)
    d.hear("Hey Vexo, tell me a joke and open the browser", owner=lambda follow_up=False: True)
    assert order == [] and d.agent.log == ["tell me a joke and open the browser"]


def test_a_command_vexo_runs_itself_is_told_in_words_and_the_ai_is_not_asked():
    told = []
    rig = DaemonRig()
    rig.daemon.tell = told.append
    rig.hear("Hey Vexo, make this window float")
    assert told == ["Float window"] and rig.agent.log == []


def test_each_step_of_a_chain_is_told():
    told = []
    rig = DaemonRig()
    rig.daemon.tell = told.append
    rig.hear("Hey Vexo, workspace 2 and then fullscreen")
    assert told == ["Workspace 2", "Fullscreen"]


def test_a_failed_command_is_not_told_as_done():
    told = []
    rig = DaemonRig(handled=False)
    rig.daemon.tell = told.append
    rig.hear("Hey Vexo, close spotify")
    assert told == []


def test_a_broken_screen_never_breaks_a_command():
    def broken(words):
        raise OSError("disk full")

    rig = DaemonRig()
    rig.daemon.tell = broken
    rig.hear("Hey Vexo, workspace 2")
    assert rig.ran == ["workspace"]


@pytest.mark.parametrize("text", ["Vexo, Vexo", "Vexo!", "Hey Vexo Vexo"])
def test_calling_its_name_while_awake_is_not_sent_to_the_ai(text):
    """Real use: "Vexo, Vexo" while awake took a 1 s AI call to be answered "Yes? What can I do for you?"."""
    r = DaemonRig()
    r.hear("Hey Vexo")
    r.hear(text)
    assert r.agent.log == [] and r.daemon.mode() == "listening"

import pytest

from vexo.daemon import AgentError, Daemon


class Agent:
    def __init__(self, reply="done"):
        self.reply, self.log = reply, []

    def ask(self, text):
        self.log.append(text)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply

    def stop(self):
        self.log.append("<stop>")

    def reset(self):
        self.log.append("<reset>")


class FakeTimer:
    def __init__(self, seconds, action):
        self.seconds, self.action, self.cancelled, self.daemon = seconds, action, False, False

    def start(self):
        pass

    def cancel(self):
        self.cancelled = True


class Rig:
    def __init__(self, reply="done", handled=True, submit=lambda f: f()):
        self.agent, self.notes, self.ran, self.now, self.timers = Agent(reply), [], [], 0.0, []
        self.log = []  # lines for the terminal, not popups
        self.daemon = Daemon(self.agent, execute=lambda a: self.ran.append(a.name) or handled,
                             notify=self.notes.append, note=self.log.append, submit=submit, clock=lambda: self.now,
                             timer=lambda s, f: self.timers.append(FakeTimer(s, f)) or self.timers[-1])

    def hear(self, text, owner=True):
        self.daemon.hear(text, lambda follow_up=False: owner)


def test_speech_without_the_phrase_is_ignored():
    r = Rig()
    r.hear("close this")
    r.hear("reply to Sam")
    assert r.ran == [] and r.agent.log == [] and r.notes == []


def test_fast_command_skips_claude_and_opens_the_window():
    r = Rig()
    r.hear("Hey Vexo, close this.")
    r.now = 7
    r.hear("fullscreen")
    r.now = 30
    r.hear("close this")
    assert r.ran == ["close", "fullscreen"] and r.agent.log == []


def test_wrong_voice_is_ignored():
    r = Rig()
    r.hear("Hey Vexo, close this", owner=False)
    assert r.ran == []


def test_other_text_and_unhandled_go_to_claude():
    r = Rig(handled=False)
    r.hear("Hey Vexo, reply to Sam")
    r.hear("open notes for Sam")
    assert r.agent.log == ["reply to Sam", "open notes for Sam"]


def test_while_busy_only_stop_works_even_without_the_phrase():
    jobs = []
    r = Rig(submit=jobs.append)
    r.hear("Hey Vexo, reply to Sam")
    r.hear("close this")
    r.hear("stop")
    assert r.ran == [] and r.agent.log == ["<stop>"]


def test_mute_and_unmute():
    r = Rig()
    r.hear("Hey Vexo, stop listening")
    r.hear("Hey Vexo, close this")
    assert r.ran == [] and r.daemon.muted
    r.hear("Hey Vexo, start listening")
    r.hear("close this")
    assert r.ran == ["close"]


@pytest.mark.parametrize("delay,answered", [(5, True), (30, False)])
def test_question_is_cancelled_when_not_answered_in_time(delay, answered):
    r = Rig("Send this?")
    r.hear("Hey Vexo, reply to Sam")
    r.now = delay
    r.hear("yes")
    assert ("yes" in r.agent.log) == answered
    assert ("<reset>" in r.agent.log) != answered


def test_claude_error_shows_popup_and_fast_commands_still_work():
    r = Rig(AgentError("limit reached"))
    r.hear("Hey Vexo, reply to Sam")
    r.hear("close this")
    assert any("unavailable" in n for n in r.notes) and r.ran == ["close"]


def test_failing_command_shows_popup():
    def boom(action):
        raise RuntimeError("hyprctl: no")

    notes = []
    d = Daemon(Agent(), execute=boom, notify=notes.append, submit=lambda f: f(), timer=FakeTimer)
    d.hear("Hey Vexo, close this", lambda follow_up=False: True)
    assert any("failed" in n for n in notes)

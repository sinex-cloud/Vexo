"""What Vexo shows on the bar."""

import json
import time

from test_daemon import Agent, FakeTimer

from vexo import status
from vexo.daemon import Daemon


class Watched:
    """A daemon that records every state it shows."""

    def __init__(self, reply="done", handled=True, submit=lambda f: f()):
        self.shown, self.now, self.timers = [], 0.0, []
        self.daemon = Daemon(
            Agent(reply), execute=lambda a: handled, notify=lambda t: None, submit=submit,
            clock=lambda: self.now, timer=lambda s, f: self.timers.append(FakeTimer(s, f)) or self.timers[-1],
            publish=lambda mode, left: self.shown.append((mode, round(left))))

    def hear(self, text):
        self.daemon.hear(text, lambda follow_up=False: True)

    @property
    def modes(self):
        return [m for m, _ in self.shown]


def test_waking_shows_listening_with_the_time_left():
    w = Watched()
    w.hear("Hey Vexo, close this")
    assert w.shown[-1] == ("listening", 20)


def test_time_left_counts_down():
    w = Watched()
    w.hear("Hey Vexo, close this")
    w.now = 8
    w.daemon._publish()
    assert w.shown[-1] == ("listening", 12)


def test_working_while_claude_runs_then_listening_again():
    jobs = []
    w = Watched(handled=False, submit=jobs.append)
    w.hear("Hey Vexo, find the video")
    assert w.shown[-1][0] == "working"
    jobs.pop()()
    assert w.shown[-1][0] == "listening"


def test_a_question_shows_asking():
    w = Watched("Send it?", handled=False)
    w.hear("Hey Vexo, reply to Sam")
    assert w.shown[-1][0] == "asking"


def test_mute_stop_and_sleep():
    w = Watched()
    w.hear("Hey Vexo, stop listening")
    assert w.shown[-1][0] == "muted"
    w.hear("Hey Vexo, start listening")
    assert w.shown[-1][0] == "listening"
    w.hear("stop")
    assert w.shown[-1] == ("sleeping", 0)
    w.hear("Hey Vexo, close this")
    w.now = 25
    w.timers[-1].action()
    assert w.shown[-1] == ("sleeping", 0)


def test_it_shows_nothing_without_a_publisher():
    d = Daemon(Agent(), execute=lambda a: True, notify=lambda t: None, submit=lambda f: f(), timer=FakeTimer)
    d.hear("Hey Vexo, close this", lambda follow_up=False: True)  # must not touch the real runtime directory


def test_the_state_file_is_json_the_bar_can_read(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    before = time.time()
    status.write("listening", 12)
    data = json.loads((tmp_path / "vexo" / "state.json").read_text())
    assert data["mode"] == "listening" and before + 11 < data["until"] < time.time() + 12
    assert (tmp_path / "vexo").stat().st_mode & 0o077 == 0  # private
    status.clear()
    assert not (tmp_path / "vexo" / "state.json").exists()


def test_a_broken_runtime_directory_does_not_stop_vexo(tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(blocker))  # cannot make a directory inside a file
    status.publish("listening", 3)
    status.clear()


def _read(tmp_path):
    return json.loads((tmp_path / "vexo" / "state.json").read_text())


def test_the_overlay_gets_level_and_reply_text(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    status.clear()
    status.write("listening", 20)
    status.level(0.6)
    status.say("Opened the browser", 4)
    data = _read(tmp_path)
    assert data["mode"] == "listening" and data["span"] == 20 and data["level"] == 0.6
    assert data["text"] == "Opened the browser" and data["text_until"] > time.time() + 3
    status.write("sleeping")  # asleep: the bars stop moving, the text stays until it expires
    data = _read(tmp_path)
    assert data["level"] == 0 and data["text"] == "Opened the browser"
    status.clear()


def test_loudness_maps_to_zero_to_one():
    import numpy as np

    assert status.loudness(np.zeros(1280, np.int16)) == 0
    assert status.loudness(np.full(1280, 3000, np.int16)) == 1  # about -21 dB: normal speech
    quiet = status.loudness(np.full(1280, 300, np.int16))
    assert 0 < quiet < 1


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

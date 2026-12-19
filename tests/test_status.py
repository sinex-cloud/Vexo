"""What Vexo shows: the state file and the overlay."""

import json
import time

import numpy as np
from helpers import FakeAgent, FakeTimer

from vexo import status
from vexo.daemon import Daemon


class Watched:
    """A daemon that records every state it shows."""

    def __init__(self, reply="done", handled=True, submit=lambda f: f()):
        self.shown, self.now, self.timers = [], 0.0, []
        self.daemon = Daemon(
            FakeAgent(reply), execute=lambda a: handled, notify=lambda t: None, submit=submit,
            clock=lambda: self.now, timer=lambda s, f: self.timers.append(FakeTimer(s, f)) or self.timers[-1],
            publish=lambda mode, left: self.shown.append((mode, round(left))))

    def hear(self, text):
        self.daemon.hear(text, lambda follow_up=False: True)

    @property
    def modes(self):
        return [m for m, _ in self.shown]


def _read(tmp_path):
    return json.loads((tmp_path / "vexo" / "state.json").read_text())


def test_overlay_is_found_by_its_plugin_folder(tmp_path, monkeypatch):
    from vexo import status

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert not status.overlay_installed()
    (tmp_path / "omarchy" / "plugins" / "someone.vexo-overlay").mkdir(parents=True)
    assert status.overlay_installed()


def test_the_step_shows_only_while_working(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    status.clear()
    status.write("working")
    status.step("Clicking")
    assert json.loads((tmp_path / "vexo" / "state.json").read_text())["step"] == "Clicking"
    status.write("listening", 20)
    assert json.loads((tmp_path / "vexo" / "state.json").read_text())["step"] == ""
    status.clear()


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
    d = Daemon(FakeAgent(), execute=lambda a: True, notify=lambda t: None, submit=lambda f: f(), timer=FakeTimer)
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

    assert status.loudness(np.zeros(1280, np.int16)) == 0
    assert status.loudness(np.full(1280, 3000, np.int16)) == 1  # about -21 dB: normal speech
    quiet = status.loudness(np.full(1280, 300, np.int16))
    assert 0 < quiet < 1


def test_a_marker_is_written_for_the_overlay_to_draw(monkeypatch):
    import json

    monkeypatch.setattr(status.time, "time", lambda: 1000.0)
    status.marker(120, 340, "eDP-2")
    saved = json.loads(status.marker_file().read_text())
    assert saved == {"x": 120, "y": 340, "monitor": "eDP-2", "at": 1000.0}
    assert not list(status.marker_file().parent.glob("*.tmp"))  # written whole, then renamed


def test_a_marker_that_cannot_be_written_never_stops_the_click(monkeypatch, tmp_path):
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("x")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(blocker))
    status.marker(1, 2, "eDP-2")  # must not raise


def test_starting_creates_the_marker_file_the_overlay_watches():
    assert not status.marker_file().exists()
    status.write("starting")
    assert json.loads(status.marker_file().read_text())["at"] == 0.0
    status.marker(5, 6, "eDP-2")
    status.write("starting")  # a restart must not wipe a marker that is showing
    assert json.loads(status.marker_file().read_text())["x"] == 5


def test_the_ai_that_is_working_is_named_and_nothing_else_is(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    status.write("working", 0, "Claude")
    assert status.working_by() == "Claude"
    assert json.loads(status.state_file().read_text())["by"] == "Claude"
    status.write("listening", 10, "Claude")  # not working: no name
    assert status.working_by() == "" and json.loads(status.state_file().read_text())["by"] == ""


def test_a_line_said_by_vexo_itself_is_marked_and_cleared_with_the_rest(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    status.say("Float window", 1.6, "Vexo")
    shown = json.loads(status.state_file().read_text())
    assert shown["text"] == "Float window" and shown["text_by"] == "Vexo"
    status.clear()
    status.write("sleeping")
    assert json.loads(status.state_file().read_text())["text_by"] == ""


def test_starting_new_work_clears_the_last_reply_so_it_cannot_read_as_done(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    status.write("sleeping")
    status.say("Opened Files.", 10, "Claude")
    status.write("working", 0, "Claude")
    shown = json.loads(status.state_file().read_text())
    assert shown["text"] == "" and shown["text_by"] == "" and shown["by"] == "Claude"
    status.say("Closed it.", 10, "Claude")  # the reply of this task arrives while still working: it is kept
    assert json.loads(status.state_file().read_text())["text"] == "Closed it."

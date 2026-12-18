"""Vexo learns: remembering what the AI did, and running it later with no AI."""

import pytest
from helpers import DaemonRig

from vexo.daemon import remember_name
from vexo.learn.store import Routines


@pytest.mark.parametrize("said,name", [
    ("remember that as morning setup", "morning setup"), ("Remember this as work mode.", "work mode"),
    ("save it as mail", "mail"), ("remember that", ""), ("open the browser", None), ("remember to buy milk", None)])
def test_remember_phrases(said, name):
    assert remember_name(said) == name


@pytest.mark.parametrize("said,name", [
    ("can you remember this as a test routine", "test routine"),
    ("Please remember that as morning setup", "morning setup"),
    ("okay remember all of this as work mode", "work mode"),
    ("remember what you just did as mail check", "mail check"),
    ("save this routine as notes mode", "notes mode"),
    ("Remember this as the test routine.", "test routine"),
    ("could you save that task under focus", "focus"),
    ("remember these steps as setup", "setup"),
])
def test_natural_ways_to_ask_it_to_remember(said, name):
    """A real user said "remember this as a test routine" in some such form and it went to the AI."""
    assert remember_name(said) == name


@pytest.mark.parametrize("said", ["remember to buy milk", "can you open the browser", "save the file", "remember my name"])
def test_other_sentences_are_not_remember_requests(said):
    assert remember_name(said) is None


def rig(tmp_path, ran):
    r = DaemonRig("Opened.", handled=False)
    r.agent.steps = [{"tool": "open_app", "args": {"name": "firefox"}}, {"tool": "screenshot", "args": {}}]
    r.daemon.routines = Routines(tmp_path / "r.json")
    r.daemon.replay = lambda steps, keep_going: ran.append(steps)
    return r


def test_remember_then_replay_without_the_ai(tmp_path):
    ran = []
    r = rig(tmp_path, ran)
    r.hear("Hey Vexo, set up my morning")
    assert r.agent.log == ["set up my morning"]  # the AI did it the first time
    r.now = 1
    r.hear("remember that as morning setup")
    assert "Remembered as morning setup" in r.notes[-1]
    r.agent.log.clear()
    r.now = 2
    r.hear("morning setup")
    assert ran == [[{"tool": "open_app", "args": {"name": "firefox"}}]]  # the looking step was not saved
    assert r.agent.log == [] and r.notes[-1] == "Done."  # no AI call, no tokens
    r.hear("set up my morning")  # the original sentence works too
    assert len(ran) == 2 and r.agent.log == []


def test_a_failing_routine_goes_to_the_ai(tmp_path):
    ran = []
    r = rig(tmp_path, ran)
    r.hear("Hey Vexo, set up my morning")
    r.hear("remember that as morning setup")
    r.daemon.replay = lambda steps, keep_going: (_ for _ in ()).throw(RuntimeError("no app called firefox"))
    r.agent.log.clear()
    r.hear("morning setup")
    assert r.agent.log == ["morning setup"]  # the AI took over


def test_nothing_to_remember_yet(tmp_path):
    r = DaemonRig("ok", handled=False)
    r.daemon.routines = Routines(tmp_path / "r.json")
    r.hear("Hey Vexo, remember that as morning setup")
    assert "nothing to remember" in r.notes[-1] and r.agent.log == []


def test_a_task_with_clicks_cannot_be_remembered(tmp_path):
    r = rig(tmp_path, [])
    r.agent.steps = [{"tool": "click", "args": {"x": 5, "y": 5}}]
    r.hear("Hey Vexo, press the button")
    r.hear("remember that as button")
    assert "clicks" in r.notes[-1] and r.daemon.routines.all() == []


def test_without_a_store_it_says_so():
    r = DaemonRig("ok", handled=False)
    r.hear("Hey Vexo, remember that as x")
    assert "cannot learn" in r.notes[-1]


def _session(tmp_path):
    """A session like a real one: two fast commands, then a task the AI did."""
    r = DaemonRig("Opened it.", handled=False)
    r.agent.steps = [{"tool": "open_app", "args": {"name": "firefox"}}, {"tool": "screenshot", "args": {}}]
    r.daemon.routines = Routines(tmp_path / "r.json")
    r.daemon.replay = lambda steps, keep_going: None
    r.daemon.execute = lambda a: a.name in ("workspace", "browser")  # these two run in the fast lane
    r.hear("Hey Vexo, workspace two")
    r.now = 1
    r.hear("new tab")
    r.now = 2
    r.hear("open firefox and go to youtube")  # the AI does this one
    return r


def test_remember_all_of_this_saves_the_fast_commands_and_the_ai_task_in_order(tmp_path):
    r = _session(tmp_path)
    r.now = 3
    r.hear("remember all of this as youtube setup")
    saved = r.daemon.routines.all()[0]["steps"]
    assert saved == [{"tool": "focus_workspace", "args": {"number": 2}},
                     {"tool": "press_keys", "args": {"keys": "ctrl+t"}},
                     {"tool": "open_app", "args": {"name": "firefox"}}]


def test_remember_that_saves_only_the_last_thing(tmp_path):
    r = _session(tmp_path)
    r.now = 3
    r.hear("remember that as just the app")
    assert r.daemon.routines.all()[0]["steps"] == [{"tool": "open_app", "args": {"name": "firefox"}}]


def test_remember_after_a_fast_command_saves_that_command(tmp_path):
    r = _session(tmp_path)
    r.now = 3
    r.hear("workspace three")
    r.now = 4
    r.hear("remember this as go three")
    assert r.daemon.routines.all()[0]["steps"] == [{"tool": "focus_workspace", "args": {"number": 3}}]


def test_old_requests_are_not_part_of_all_of_this(tmp_path):
    r = _session(tmp_path)
    r.now = 5000  # long after: that session is over
    r.hear("Hey Vexo, workspace four")
    r.now = 5001
    r.hear("remember all of this as fresh")
    assert r.daemon.routines.all()[0]["steps"] == [{"tool": "focus_workspace", "args": {"number": 4}}]


def test_a_saved_routine_starts_a_new_history(tmp_path):
    r = _session(tmp_path)
    r.now = 3
    r.hear("remember all of this as first")
    r.now = 4
    r.hear("remember all of this as second")
    assert "nothing to remember" in r.notes[-1]


def test_one_step_that_cannot_be_remembered_says_which(tmp_path):
    r = _session(tmp_path)
    r.daemon.execute = lambda a: True
    r.now = 3
    r.hear("volume up")
    r.now = 4
    r.hear("remember all of this as loud")
    assert "volume" in r.notes[-1] and r.daemon.routines.all() == []


def test_a_task_that_switched_windows_by_address_is_remembered_by_app(tmp_path, monkeypatch):
    """The AI focuses windows by address, which changes every time. The routine keeps the app instead."""
    from vexo import desktop

    monkeypatch.setattr(desktop, "windows", lambda: [{"address": "0xab", "class": "brave-browser"}])
    r = DaemonRig("Switched.", handled=False)
    r.agent.steps = [{"tool": "focus_window", "args": {"address": "0xab"}}, {"tool": "press_keys", "args": {"keys": "ctrl+t"}}]
    r.daemon.routines = Routines(tmp_path / "r.json")
    r.hear("Hey Vexo, go to my browser and open a tab")
    r.now = 1
    r.hear("remember that as browser tab")
    assert r.daemon.routines.all()[0]["steps"] == [{"tool": "focus_app", "args": {"app": "brave-browser"}},
                                                   {"tool": "press_keys", "args": {"keys": "ctrl+t"}}]

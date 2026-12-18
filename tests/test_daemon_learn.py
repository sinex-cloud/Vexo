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

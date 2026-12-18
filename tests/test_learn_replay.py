"""Replaying saved steps on the desktop."""

import pytest

from vexo import desktop
from vexo.learn import replay


@pytest.fixture
def done(monkeypatch):
    calls = []
    monkeypatch.setattr(desktop, "open_app", lambda name: calls.append(("open", name)) or True)
    monkeypatch.setattr(desktop, "focus_workspace", lambda n: calls.append(("workspace", n)))
    monkeypatch.setattr(desktop, "move_to_workspace", lambda n: calls.append(("move", n)))
    monkeypatch.setattr(desktop, "fullscreen", lambda: calls.append(("fullscreen",)))
    monkeypatch.setattr(desktop, "press", lambda k: calls.append(("keys", k)))
    monkeypatch.setattr(desktop, "type_text", lambda t: calls.append(("type", t)))
    monkeypatch.setattr(desktop, "scroll_window", lambda d, a: calls.append(("scroll", d, a)))
    return calls


def step(tool, **args):
    return {"tool": tool, "args": args}


def test_steps_run_in_order_with_a_pause_after_each(done):
    pauses = []
    replay.run([step("open_app", name="firefox"), step("press_keys", keys="ctrl+l"), step("type_text", text="github.com"),
                step("focus_workspace", number="2"), step("scroll", direction="down")], sleep=pauses.append)
    assert done == [("open", "firefox"), ("keys", "ctrl+l"), ("type", "github.com"), ("workspace", 2), ("scroll", "down", 5)]
    assert pauses == [replay.APP_START] + [replay.SETTLE] * 4


def test_stop_ends_it_quietly(done):
    alive = iter([True, False])
    replay.run([step("fullscreen"), step("fullscreen")], keep_going=lambda: next(alive), sleep=lambda s: None)
    assert done == [("fullscreen",)]


def test_an_unknown_app_raises_so_the_ai_can_take_over(monkeypatch):
    monkeypatch.setattr(desktop, "open_app", lambda name: False)
    with pytest.raises(RuntimeError, match="no app called nothing"):
        replay.run([step("open_app", name="nothing")], sleep=lambda s: None)


def test_a_failing_step_raises(monkeypatch):
    def broken(keys):
        raise OSError("wtype not found")

    monkeypatch.setattr(desktop, "press", broken)
    with pytest.raises(OSError):
        replay.run([step("press_keys", keys="a")], sleep=lambda s: None)


def test_a_saved_step_with_a_workspace_that_does_not_exist_fails_so_the_ai_takes_over(monkeypatch):
    moved = []
    monkeypatch.setattr(desktop, "focus_workspace", moved.append)
    with pytest.raises(RuntimeError, match="workspace 99999 does not exist"):
        replay.run([{"tool": "focus_workspace", "args": {"number": 99999}}], sleep=lambda s: None)
    assert moved == []


def test_replay_focuses_the_app_or_fails_so_the_ai_takes_over(monkeypatch):
    seen = []
    monkeypatch.setattr(desktop, "focus_app", lambda app: seen.append(app) or app == "firefox")
    replay.run([{"tool": "focus_app", "args": {"app": "firefox"}}], sleep=lambda s: None)
    assert seen == ["firefox"]
    with pytest.raises(RuntimeError, match="no brave window"):
        replay.run([{"tool": "focus_app", "args": {"app": "brave"}}], sleep=lambda s: None)

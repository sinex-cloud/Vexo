"""What Claude is doing, the stop shortcut, and your own instructions."""

import json
import os
import signal
import sys
from pathlib import Path

from test_daemon import Rig

from vexo import __main__ as app
from vexo import agent, status
from vexo.agent import Claude, step_text

FAKE = [sys.executable, str(Path(__file__).with_name("fake_claude.py"))]


def test_tool_calls_read_like_actions():
    assert step_text("mcp__vexo__click", {"x": 1}) == "Clicking"
    assert step_text("mcp__vexo__open_app", {"name": "firefox"}) == "Opening firefox"
    assert step_text("mcp__vexo__something_new", {}) == "Working"


def test_the_agent_reports_each_tool_call_while_it_works():
    c = Claude([*FAKE, "tools"])
    steps = []
    c.on_step = steps.append
    assert c.ask("open firefox").startswith("ok")
    assert steps == ["Opening firefox"]
    c.stop()


def test_the_step_shows_only_while_working(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    status.clear()
    status.write("working")
    status.step("Clicking")
    assert json.loads((tmp_path / "vexo" / "state.json").read_text())["step"] == "Clicking"
    status.write("listening", 20)
    assert json.loads((tmp_path / "vexo" / "state.json").read_text())["step"] == ""
    status.clear()


def test_your_instructions_join_the_prompt(tmp_path, monkeypatch):
    rules = tmp_path / "instructions.txt"
    monkeypatch.setattr(agent, "INSTRUCTIONS_FILE", rules)
    assert agent.instructions() == ""  # no file: nothing added
    rules.write_text("My browser is Zen.\n")
    assert "My browser is Zen." in agent.instructions()
    assert "My browser is Zen." in agent.command()[-1]
    rules.write_text("x" * 5000)
    assert len(agent.instructions()) < 2200


def test_the_stop_shortcut_puts_it_to_sleep():
    jobs = []
    r = Rig(handled=False, submit=jobs.append)
    r.hear("Hey Vexo, open the chess site")
    r.daemon.stop_now()
    assert r.daemon.mode() == "sleeping" and r.agent.log == ["<stop>"]


def test_vexo_stop_signals_the_running_process(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    (tmp_path / "vexo").mkdir()
    status.pid_file().write_text(str(os.getpid()))
    got = []
    signal.signal(signal.SIGUSR1, lambda *_: got.append(1))
    app.stop_running()
    assert got == [1]


def test_vexo_stop_says_so_when_it_is_not_running(tmp_path, monkeypatch):
    import pytest

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    with pytest.raises(SystemExit):
        app.stop_running()


def test_version_flag_prints_the_package_version(capsys):
    import pytest

    with pytest.raises(SystemExit) as e:
        app.main(["--version"])
    assert e.value.code == 0 and capsys.readouterr().out.startswith("vexo ")

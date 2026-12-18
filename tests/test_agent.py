"""The Claude CLI process: requests, steps, timeouts, your instructions."""

import sys
import time
from pathlib import Path

import pytest

from vexo import agent
from vexo.agent import Claude, command, environment, step_text
from vexo.daemon import AgentError

FAKE = [sys.executable, str(Path(__file__).with_name("fake_claude.py"))]


def test_keeps_one_process():
    c = Claude(FAKE)
    assert c.ask("a") == "ok: a"
    pid = c.proc.pid
    assert c.ask("b") == "ok: b" and c.proc.pid == pid
    c.stop()
    assert c.ask("c") == "ok: c" and c.proc.pid != pid


def test_starts_fresh_after_many_turns(monkeypatch):
    monkeypatch.setattr(agent, "MAX_TURNS", 2)
    c = Claude(FAKE)
    c.ask("a")
    pid = c.proc.pid
    c.ask("b")
    c.ask("c")
    assert c.proc.pid != pid


@pytest.mark.parametrize("argv", [FAKE + ["limit"], FAKE + ["hang"], ["/nonexistent"]])
def test_failures_raise(argv):
    with pytest.raises(AgentError):
        Claude(argv, timeout=1).ask("a")


def test_uses_the_plan_not_an_api_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert "ANTHROPIC_API_KEY" not in environment()


def test_claude_gets_no_shell_or_file_tools():
    argv = command()
    assert argv[argv.index("--tools") + 1] == ""
    assert argv[argv.index("--allowedTools") + 1] == "mcp__vexo"
    assert "--strict-mcp-config" in argv


def test_timeout_covers_the_whole_request():
    chatty = "import time\nwhile True:\n    print('{\"type\": \"system\"}', flush=True); time.sleep(0.2)"
    start = time.monotonic()
    with pytest.raises(AgentError):
        Claude([sys.executable, "-c", chatty], timeout=1).ask("a")
    assert time.monotonic() - start < 3


def test_missing_claude_does_not_stop_the_service():
    notes = []
    Claude(["/nonexistent"]).warm_up(notes.append)
    assert any("unavailable" in n for n in notes)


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


def test_your_instructions_join_the_prompt(tmp_path, monkeypatch):
    rules = tmp_path / "instructions.txt"
    monkeypatch.setattr(agent, "INSTRUCTIONS_FILE", rules)
    assert agent.instructions() == ""  # no file: nothing added
    rules.write_text("My browser is Zen.\n")
    assert "My browser is Zen." in agent.instructions()
    assert "My browser is Zen." in agent.command()[-1]
    rules.write_text("x" * 5000)
    assert len(agent.instructions()) < 2200

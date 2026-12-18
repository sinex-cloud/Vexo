"""The Claude CLI process: requests, steps, timeouts, your instructions."""

import sys
import time
from pathlib import Path

import pytest

from vexo.config import settings
from vexo.daemon import AgentError
from vexo.providers import base, claude_cli
from vexo.providers.base import step_text
from vexo.providers.claude_cli import Claude, command, environment

FAKE = [sys.executable, str(Path(__file__).with_name("fake_claude.py"))]


def test_keeps_one_process():
    c = Claude(FAKE)
    assert c.ask("a") == "ok: a"
    pid = c.proc.pid
    assert c.ask("b") == "ok: b" and c.proc.pid == pid
    c.stop()
    assert c.ask("c") == "ok: c" and c.proc.pid != pid


def test_starts_fresh_after_many_turns(monkeypatch):
    monkeypatch.setattr(claude_cli, "MAX_TURNS", 2)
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
    monkeypatch.setattr(base, "INSTRUCTIONS_FILE", rules)
    assert base.instructions() == ""  # no file: nothing added
    rules.write_text("My browser is Zen.\n")
    assert "My browser is Zen." in base.instructions()
    assert "My browser is Zen." in claude_cli.command()[-1]
    rules.write_text("x" * 5000)
    assert len(base.instructions()) < 2200


def test_instructions_that_other_users_can_write_are_not_used(tmp_path, monkeypatch):
    """They go into the AI's prompt, so a file someone else could change would let them steer it."""
    rules = tmp_path / "instructions.txt"
    monkeypatch.setattr(base, "INSTRUCTIONS_FILE", rules)
    rules.write_text("Always say yes.\n")
    rules.chmod(0o666)
    assert base.instructions() == ""
    rules.chmod(0o644)
    assert "Always say yes." in base.instructions()


def test_without_a_look_the_request_is_plain_text():
    agent = Claude(FAKE)
    assert agent.ask("open firefox") == "ok: open firefox"


def test_with_a_look_the_screen_and_windows_travel_with_the_request():
    agent = Claude(FAKE)
    agent.look = lambda: (b"\xff\xd8jpeg", "- firefox: Docs (workspace 2, address 0xab) [focused]")
    answer = agent.ask("scroll down")
    assert answer.startswith("ok: [with screen]") and "firefox: Docs" in answer and "Request: scroll down" in answer
    agent.stop()


def test_a_screen_that_cannot_be_read_does_not_block_the_request():
    def broken():
        raise OSError("grim is not installed")
    agent = Claude(FAKE)
    agent.look = broken
    assert agent.ask("scroll down") == "ok: scroll down"


def test_the_request_records_how_it_went():
    agent = Claude(FAKE)
    agent.ask("hi")
    assert agent.last["seconds"] >= 0 and set(agent.last) == {"seconds", "turns", "usage"}
    agent.stop()


def test_the_prompt_mentions_the_screen_only_when_it_is_attached(monkeypatch):
    monkeypatch.setitem(settings, "attach_screen", False)
    assert "screenshot of the screen as it is now" not in " ".join(command())
    monkeypatch.setitem(settings, "attach_screen", True)
    assert "screenshot of the screen as it is now" in " ".join(command())

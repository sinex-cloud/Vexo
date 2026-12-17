import sys
from pathlib import Path

import pytest

from vexo import agent
from vexo.agent import Claude, command, environment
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

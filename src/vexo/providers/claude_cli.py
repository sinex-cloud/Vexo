"""Claude through the Claude Code CLI: one process kept running, so each request starts fast. Uses your Claude plan."""

import base64
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time

from vexo.config import DATA_DIR, settings
from vexo.daemon import AgentError, is_question
from vexo.log import log
from vexo.providers.base import MAX_TURNS, step_text, system_prompt


def command() -> list[str]:
    tools = {"mcpServers": {"vexo": {"command": sys.executable, "args": ["-m", "vexo.tools"]}}}
    return [
        "claude", "-p", "--model", settings["claude_model"], "--effort", "low",
        "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
        "--setting-sources", "", "--strict-mcp-config", "--mcp-config", json.dumps(tools),
        "--tools", "", "--allowedTools", "mcp__vexo", "--no-session-persistence",
        "--system-prompt", system_prompt(),
    ]


def environment() -> dict[str, str]:
    """Without API keys, so requests use the Claude plan."""
    drop = {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDECODE", "MAX_THINKING_TOKENS"}
    return {k: v for k, v in os.environ.items() if k not in drop}


class Claude:
    def __init__(self, argv: list[str] | None = None, timeout: float = 120):
        self.argv, self.timeout = argv or command(), timeout
        self.proc = None
        self.on_step = None  # on_step("Clicking"): what Claude is doing right now
        self.look = None  # look() -> (jpeg bytes, windows as text): sent with each request, so no turn is spent looking
        self.last: dict = {}  # how the last request went: seconds, model turns, token usage
        self.steps: list[dict] = []  # the tool calls of the last request, for Vexo to learn from
        self.turns = 0
        self._lines: queue.Queue = queue.Queue()

    def start(self) -> None:
        if self.proc and self.proc.poll() is None:
            return
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        try:
            self.proc = subprocess.Popen(
                self.argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                env=environment(), cwd=DATA_DIR, start_new_session=True,
            )
        except OSError as e:
            raise AgentError(f"cannot start claude: {e}") from e
        self.turns = 0
        self._lines = lines = queue.Queue()
        stdout = self.proc.stdout

        def read() -> None:
            for line in stdout:
                lines.put(line)
            lines.put(None)

        threading.Thread(target=read, daemon=True).start()

    def warm_up(self, notify) -> None:
        """Start early. A missing Claude must not stop the fast commands."""
        try:
            self.start()
        except AgentError as e:
            notify(f"Claude is unavailable: {e}")

    def stop(self) -> None:
        """Ends the process and its tools at once; the next request starts a new one."""
        proc, self.proc = self.proc, None
        if proc and proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()

    reset = stop

    def _content(self, text: str):
        """The request as text, or with the screen attached when `look` is set. A failed look never blocks a request."""
        if not self.look:
            return text
        try:
            jpeg, windows = self.look()
        except Exception as e:  # any failure: the model can still call its screenshot tool
            log.warning(f"could not attach the screen: {e}")
            return text
        data = base64.b64encode(jpeg).decode()
        image = {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}}
        return [image, {"type": "text", "text": f"Open windows:\n{windows}\n\nRequest: {text}"}]

    def ask(self, text: str) -> str:
        if self.turns >= MAX_TURNS:
            self.stop()
        self.start()
        proc, lines = self.proc, self._lines
        message = {"type": "user", "message": {"role": "user", "content": self._content(text)}}
        started = time.monotonic()
        self.steps = []
        try:
            proc.stdin.write(json.dumps(message) + "\n")
            proc.stdin.flush()
            deadline = time.monotonic() + self.timeout  # for the whole request
            while (line := lines.get(timeout=max(0, deadline - time.monotonic()))) is not None:
                reply = json.loads(line)
                if reply.get("type") == "assistant":
                    for block in reply.get("message", {}).get("content", []):
                        if isinstance(block, dict) and block.get("type") == "tool_use":
                            name, args = block.get("name", ""), block.get("input") or {}
                            self.steps.append({"tool": name.rsplit("__", 1)[-1], "args": args})
                            if self.on_step:
                                self.on_step(step_text(name, args))
                if reply.get("type") != "result":
                    continue
                answer = reply.get("result") or reply.get("subtype", "no answer")
                if reply.get("is_error"):
                    raise AgentError(answer)
                # never throw away a conversation that is waiting for a yes
                self.turns = 0 if is_question(answer) else self.turns + 1
                self.last = {"seconds": time.monotonic() - started, "turns": reply.get("num_turns"),
                             "usage": reply.get("usage")}
                return answer
            raise AgentError("claude stopped")
        except queue.Empty:
            self.stop()
            raise AgentError(f"no answer after {self.timeout:.0f}s") from None
        except (OSError, ValueError) as e:
            self.stop()
            raise AgentError(str(e)) from e

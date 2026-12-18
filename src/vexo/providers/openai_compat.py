"""Any OpenAI-compatible chat API: OpenAI, OpenRouter, Gemini's compatible endpoint, Ollama, LM Studio, vLLM.

Plain HTTPS with the standard library. The model calls the same tools as Claude (`vexo.tools`), run here in-process."""

import asyncio
import functools
import http.client
import json
import os
import threading
import time
from urllib.parse import urlparse

from vexo.daemon import AgentError, is_question
from vexo.providers.base import MAX_TURNS, step_text, system_prompt

MAX_MODEL_CALLS = 12  # per request: one per round of tool calls, so a runaway model cannot loop forever
_GONE = "[earlier screenshot removed]"


@functools.cache
def _tool_specs() -> list[dict]:
    from vexo import tools

    listed = asyncio.run(tools.server.list_tools())
    return [{"type": "function", "function": {"name": t.name, "description": t.description or "", "parameters": t.input_schema}}
            for t in listed]


def _run_tool(name: str, args: dict) -> tuple[str, list[str]]:
    """Run one of our tools. Returns its text and its screenshots as base64 jpeg."""
    from vexo import tools

    try:
        result = asyncio.run(tools.server.call_tool(name, args))
    except Exception as e:  # a bad tool name or arguments from the model: tell it, so it can fix them
        return f"error: {e}", []
    text = [c.text for c in result.content if getattr(c, "type", "") == "text"]
    images = [c.data for c in result.content if getattr(c, "type", "") == "image"]
    return ("\n".join(text) or ("error" if result.is_error else "ok")), images


class OpenAICompatible:
    def __init__(self, base_url: str, model: str, key_env: str = "OPENAI_API_KEY", vision: bool = True,
                 timeout: float = 120):
        self.url, self.model, self.key_env, self.vision, self.timeout = base_url.rstrip("/"), model, key_env, vision, timeout
        self.on_step = None
        self.look = None
        self.last: dict = {}
        self.steps: list[dict] = []  # the tool calls of the last request, for Vexo to learn from
        self._messages: list[dict] = []
        self._asks = 0
        self._conn: http.client.HTTPConnection | None = None
        self._lock = threading.Lock()
        self._tools: list[dict] | None = None

    def warm_up(self, notify) -> None:
        if not self.model:
            notify("No AI model chosen: set openai_model in ~/.config/vexo/config.toml")
        elif not self._key() and not self._local():
            notify(f"No API key: set the environment variable {self.key_env}")

    def stop(self) -> None:
        """Cuts the request in flight; the conversation starts again."""
        with self._lock:
            conn, self._conn = self._conn, None
        if conn:
            conn.close()
        self._messages, self._asks = [], 0

    reset = stop

    def _local(self) -> bool:
        return urlparse(self.url).hostname in {"localhost", "127.0.0.1", "::1"}

    def _key(self) -> str:
        return os.environ.get(self.key_env, "")

    def _post(self, body: dict) -> dict:
        parts = urlparse(self.url)
        if self._key() and parts.scheme != "https" and not self._local():
            raise AgentError(f"refusing to send your API key over plain http to {parts.hostname}: use an https address")
        connect = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        conn = connect(parts.hostname, parts.port, timeout=self.timeout)
        headers = {"Content-Type": "application/json"}
        if self._key():
            headers["Authorization"] = f"Bearer {self._key()}"
        with self._lock:
            self._conn = conn
        try:
            conn.request("POST", f"{parts.path}/chat/completions", json.dumps(body), headers)
            response = conn.getresponse()
            data = response.read()
        except (OSError, http.client.HTTPException) as e:
            raise AgentError(f"cannot reach {parts.hostname}: {e}") from e
        finally:
            with self._lock:
                self._conn = None
            conn.close()
        if response.status != 200:
            raise AgentError(_http_error(response.status, data))
        try:
            return json.loads(data)
        except ValueError as e:
            raise AgentError("the service did not answer with JSON") from e

    def _content(self, text: str):
        if not self.look or not self.vision:
            return text
        try:
            jpeg, windows = self.look()
        except Exception:  # a failed look never blocks a request
            return text
        return _with_image(f"Open windows:\n{windows}\n\nRequest: {text}", _b64(jpeg))

    def _forget_old_images(self) -> None:
        """Only the newest screenshot stays in the conversation, so tokens do not pile up."""
        seen = False
        for message in reversed(self._messages):
            content = message.get("content")
            if message.get("role") != "user" or not isinstance(content, list):
                continue
            for i, part in enumerate(content):
                if part.get("type") == "image_url":
                    if seen:
                        content[i] = {"type": "text", "text": _GONE}
                    seen = True

    def ask(self, text: str) -> str:
        if not self.model:
            raise AgentError("no AI model chosen: set openai_model in ~/.config/vexo/config.toml")
        if self._asks >= MAX_TURNS:
            self.stop()
        if self._tools is None:
            self._tools = _tool_specs()
        if not self._messages:
            self._messages = [{"role": "system", "content": system_prompt()}]
        self._messages.append({"role": "user", "content": self._content(text)})
        messages = self._messages
        try:
            return self._converse(messages)
        except AgentError:
            if messages is self._messages:  # half a conversation (a tool call without its result) would break the next request
                self._messages = []
            raise

    def _converse(self, messages: list[dict]) -> str:
        started, calls, usage = time.monotonic(), 0, {}
        self.steps = []
        for _ in range(MAX_MODEL_CALLS):
            self._forget_old_images()
            reply = self._post({"model": self.model, "messages": messages, "tools": self._tools})
            if messages is not self._messages:  # stop() was called while the request was in flight
                raise AgentError("stopped")
            calls += 1
            usage = reply.get("usage") or usage
            try:
                message = reply["choices"][0]["message"]
            except (KeyError, IndexError, TypeError) as e:
                raise AgentError("the service sent an answer in an unknown format") from e
            # some services (Gemini) call the model's role "model"; the next request must say "assistant"
            messages.append({**{k: v for k, v in message.items() if v is not None}, "role": "assistant"})
            requests = message.get("tool_calls") or []
            if not requests:
                answer = (message.get("content") or "").strip() or "no answer"
                self._asks = 0 if is_question(answer) else self._asks + 1
                self.last = {"seconds": time.monotonic() - started, "turns": calls, "usage": usage}
                return answer
            screens = []
            for request in requests:
                try:
                    name, call_id = request["function"]["name"], request["id"]
                    args = json.loads(request["function"].get("arguments") or "{}")
                except (KeyError, TypeError) as e:
                    raise AgentError("the service sent an answer in an unknown format") from e
                except ValueError:
                    args = None
                if not isinstance(args, dict):
                    args = None
                if args is not None:
                    self.steps.append({"tool": name, "args": args})
                if self.on_step:
                    self.on_step(step_text(name, args or {}))
                result, images = ("error: the arguments were not valid JSON", []) if args is None else _run_tool(name, args)
                messages.append({"role": "tool", "tool_call_id": call_id, "content": result})
                screens += images
            if screens and self.vision:  # a tool message cannot hold an image, so the screen follows as a user message
                messages.append({"role": "user", "content": _with_image("The screen after your action.", screens[-1])})
        raise AgentError(f"no answer after {MAX_MODEL_CALLS} model calls")


def _b64(jpeg: bytes) -> str:
    import base64

    return base64.b64encode(jpeg).decode()


def _with_image(text: str, b64jpeg: str) -> list[dict]:
    return [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64jpeg}"}}, {"type": "text", "text": text}]


def _http_error(status: int, body: bytes) -> str:
    detail = body.decode(errors="replace")[:200]
    try:
        detail = json.loads(body)["error"]["message"][:200]
    except (ValueError, KeyError, TypeError):
        pass
    hints = {401: "the API key was rejected", 403: "the API key is not allowed to do this",
             404: "the model or the address was not found", 429: "rate limit reached (free models allow few requests)"}
    return f"{hints.get(status, f'HTTP {status}')}: {detail}"

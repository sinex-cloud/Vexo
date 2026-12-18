"""The OpenAI-compatible adapter, against a small fake server that plays the model."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from vexo.daemon import AgentError
from vexo.providers import openai_compat
from vexo.providers.openai_compat import OpenAICompatible


class FakeApi:
    """Answers each request with the next scripted reply and keeps what it was sent."""

    def __init__(self, *replies):
        self.replies, self.requests, self.headers = list(replies), [], []
        api = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                api.requests.append(json.loads(json.dumps(body)))  # a copy: the adapter keeps changing its own list
                api.headers.append(dict(self.headers))
                status, payload = api.replies.pop(0)
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"

    def close(self):
        self.server.shutdown()


def say(text):
    return 200, {"choices": [{"message": {"role": "assistant", "content": text}}], "usage": {"total_tokens": 7}}


def use(name, args, call_id="call_1"):
    call = {"id": call_id, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}
    return 200, {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [call]}}]}


@pytest.fixture
def api():
    made = []

    def make(*replies):
        made.append(FakeApi(*replies))
        return made[-1]

    yield make
    for a in made:
        a.close()


@pytest.fixture(autouse=True)
def no_desktop(monkeypatch):
    """Tools would click on a real desktop: record the calls instead."""
    ran = []
    monkeypatch.setattr(openai_compat, "_run_tool", lambda name, args: (ran.append((name, args)) or "opened", []))
    return ran


def model(api, **kw):
    return OpenAICompatible(api.url, "test-model", **kw)


def test_a_plain_answer(api):
    a = api(say("Done."))
    m = model(a)
    assert m.ask("hello") == "Done."
    request = a.requests[0]
    assert request["model"] == "test-model"
    assert request["messages"][0]["role"] == "system" and request["messages"][1] == {"role": "user", "content": "hello"}
    assert {t["function"]["name"] for t in request["tools"]} >= {"click", "open_app", "screenshot"}
    assert m.last["turns"] == 1 and m.last["usage"] == {"total_tokens": 7}


def test_the_model_uses_a_tool_then_answers(api, no_desktop):
    a = api(use("open_app", {"name": "firefox"}), say("Opened Firefox."))
    steps = []
    m = model(a)
    m.on_step = steps.append
    assert m.ask("open firefox") == "Opened Firefox."
    assert no_desktop == [("open_app", {"name": "firefox"})] and steps == ["Opening firefox"]
    tool_message = a.requests[1]["messages"][-1]
    assert tool_message == {"role": "tool", "tool_call_id": "call_1", "content": "opened"}
    assert m.last["turns"] == 2


def test_the_key_is_sent_from_the_environment_never_stored(api, monkeypatch):
    monkeypatch.setenv("MY_KEY", "secret-123")
    a = api(say("ok"))
    model(a, key_env="MY_KEY").ask("hi")
    assert a.headers[0]["Authorization"] == "Bearer secret-123"


def test_a_local_server_needs_no_key(api, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    notes = []
    m = model(api(say("ok")))
    m.warm_up(notes.append)
    assert notes == []  # 127.0.0.1 is local


def test_a_remote_service_without_a_key_is_explained(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    notes = []
    OpenAICompatible("https://api.example.com/v1", "m").warm_up(notes.append)
    assert "OPENAI_API_KEY" in notes[0]


def test_no_model_chosen_is_explained():
    notes = []
    m = OpenAICompatible("http://localhost:1/v1", "")
    m.warm_up(notes.append)
    assert "openai_model" in notes[0]
    with pytest.raises(AgentError, match="openai_model"):
        m.ask("hi")


@pytest.mark.parametrize("status,hint", [(401, "key was rejected"), (429, "rate limit"), (404, "not found"), (500, "HTTP 500")])
def test_http_errors_read_like_sentences(api, status, hint):
    with pytest.raises(AgentError, match=hint):
        model(api((status, {"error": {"message": "nope"}}))).ask("hi")


def test_an_unreachable_service_is_an_error_not_a_crash():
    with pytest.raises(AgentError, match="cannot reach"):
        OpenAICompatible("http://127.0.0.1:9/v1", "m", timeout=1).ask("hi")


def test_garbage_from_the_service_is_an_error(api):
    with pytest.raises(AgentError, match="unknown format"):
        model(api((200, {"nothing": 1}))).ask("hi")


def test_the_conversation_continues_between_requests(api):
    a = api(say("one"), say("two"))
    m = model(a)
    m.ask("first")
    m.ask("second")
    roles = [x["role"] for x in a.requests[1]["messages"]]
    assert roles == ["system", "user", "assistant", "user"]


def test_an_error_does_not_leave_a_broken_conversation(api):
    a = api(use("click", {"x": 1, "y": 2}), (500, {}), say("fine"))
    m = model(a)
    with pytest.raises(AgentError):
        m.ask("click it")
    assert m.ask("again") == "fine"
    assert [x["role"] for x in a.requests[2]["messages"]] == ["system", "user"]  # started over


def test_stop_starts_a_new_conversation(api):
    a = api(say("one"), say("two"))
    m = model(a)
    m.ask("first")
    m.stop()
    m.ask("second")
    assert [x["role"] for x in a.requests[1]["messages"]] == ["system", "user"]


def test_a_runaway_model_is_cut_off(api, monkeypatch):
    monkeypatch.setattr(openai_compat, "MAX_MODEL_CALLS", 3)
    a = api(*[use("screenshot", {}, f"c{i}") for i in range(3)])
    with pytest.raises(AgentError, match="3 model calls"):
        model(a).ask("loop")


def test_bad_tool_arguments_go_back_to_the_model(api, no_desktop):
    bad = {"id": "c1", "type": "function", "function": {"name": "click", "arguments": "{not json"}}
    a = api((200, {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [bad]}}]}), say("sorry"))
    assert model(a).ask("click") == "sorry"
    assert no_desktop == [] and "not valid JSON" in a.requests[1]["messages"][-1]["content"]


def test_the_screen_is_attached_and_old_screens_are_dropped(api):
    a = api(say("one"), say("two"))
    m = model(a)
    m.look = lambda: (b"\xff\xd8jpeg", "- firefox")
    m.ask("first")
    m.ask("second")
    first_user = a.requests[1]["messages"][1]["content"]
    second_user = a.requests[1]["messages"][3]["content"]
    assert first_user[0] == {"type": "text", "text": "[earlier screenshot removed]"}
    assert second_user[0]["type"] == "image_url" and "Open windows:\n- firefox" in second_user[1]["text"]


def test_a_model_without_vision_gets_no_images(api):
    a = api(say("ok"))
    m = model(a, vision=False)
    m.look = lambda: (b"\xff\xd8jpeg", "- firefox")
    m.ask("hi")
    assert a.requests[0]["messages"][1]["content"] == "hi"


def test_a_service_that_names_the_role_model_is_sent_back_as_assistant(api):
    odd = (200, {"choices": [{"message": {"role": "model", "content": "one"}}]})
    a = api(odd, say("two"))
    m = model(a)
    m.ask("first")
    m.ask("second")
    assert [x["role"] for x in a.requests[1]["messages"]] == ["system", "user", "assistant", "user"]


def test_the_key_is_never_sent_over_plain_http_to_another_machine(monkeypatch):
    monkeypatch.setenv("MY_KEY", "secret-123")

    def no_connection(*args, **kwargs):
        raise AssertionError("connected over plain http with a key")

    monkeypatch.setattr(openai_compat.http.client, "HTTPConnection", no_connection)
    with pytest.raises(AgentError, match="plain http"):
        OpenAICompatible("http://api.example.com/v1", "m", key_env="MY_KEY").ask("hi")


@pytest.mark.parametrize("arguments", ["[1, 2]", "5", '"text"', "null"])
def test_arguments_that_are_not_an_object_are_reported_to_the_model(api, no_desktop, arguments):
    call = {"id": "c1", "type": "function", "function": {"name": "click", "arguments": arguments}}
    a = api((200, {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [call]}}]}), say("Sorry."))
    assert model(a).ask("click") == "Sorry."
    assert no_desktop == []
    assert "not valid" in a.requests[1]["messages"][-1]["content"]


def test_a_tool_call_without_a_name_is_an_error_not_a_crash(api):
    broken = {"id": "c1", "type": "function"}
    a = api((200, {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [broken]}}]}))
    with pytest.raises(AgentError, match="unknown format"):
        model(a).ask("hi")

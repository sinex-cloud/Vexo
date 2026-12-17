"""One test per problem the final review found."""

import subprocess
import sys
import time
from pathlib import Path

import pytest

from test_daemon import Rig
from vexo import desktop, fastlane, speech
from vexo.agent import Claude
from vexo.daemon import AgentError
from vexo.wake import strip_wake


def test_follow_ups_need_the_owners_voice():
    r = Rig()
    r.hear("Hey Vexo, close this")
    r.hear("close this", owner=False)
    r.hear("reply to Sam", owner=False)
    assert r.ran == ["close"] and r.agent.log == []


@pytest.mark.parametrize("noise", [
    "Vexo.", "Thank you very much.", "Thank you. Thank you.", "Okay.", "Yeah.", "Bye-bye.",
    "So...", "*coughs*",
])
def test_noise_inventions_are_dropped(noise):
    assert speech.clean(noise) == ""


def test_yes_and_no_survive_the_noise_filter():
    assert speech.clean("Yes.") == "Yes." and speech.clean("No.") == "No."


def test_answer_spoken_before_the_question_does_not_count():
    jobs = []
    r = Rig("Send it?", submit=jobs.append)
    r.hear("Hey Vexo, reply to Sam")
    r.now = 10
    jobs.pop()()  # the question arrives
    r.daemon.hear("yeah sure", lambda follow_up=False: True, spoken_at=9)
    assert jobs == [] and r.daemon.pending


def test_addressed_fast_commands_work_while_claude_is_busy():
    jobs = []
    r = Rig(submit=jobs.append)
    r.hear("Hey Vexo, reply to Sam")
    r.hear("Hey Vexo, volume down")
    r.hear("Hey Vexo, write an email")
    assert r.ran == ["volume"] and len(jobs) == 1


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


@pytest.mark.parametrize("said", ["Stop, stop.", "Stop it.", "stop now"])
def test_stop_variants(said):
    assert fastlane.match(said) == fastlane.Action("stop")


@pytest.mark.parametrize("said", ["A video of that is online.", "A veto would stop it."])
def test_ordinary_speech_does_not_wake(said):
    assert strip_wake(said) is None


def test_question_without_final_question_mark_still_expires():
    r = Rig("Send it? (yes/no)")
    r.hear("Hey Vexo, reply to Sam")
    r.now = 60
    r.hear("Hey Vexo, yes")
    assert "<reset>" in r.agent.log


def test_stop_closes_the_window():
    jobs = []
    r = Rig(submit=jobs.append)
    r.hear("Hey Vexo, reply to Sam")
    r.hear("stop")
    jobs.pop()()
    r.hear("close this")
    assert r.ran == []


def test_questions_stay_visible_for_the_whole_window(monkeypatch):
    calls = []
    monkeypatch.setattr(desktop, "_run", lambda argv, **kw: calls.append(argv))
    desktop.notify("Send it?")
    assert calls[0][calls[0].index("-t") + 1] == str(int(desktop.settings["window"] * 1000))


def test_notification_failure_is_harmless(monkeypatch):
    def fail(argv, **kw):
        raise subprocess.TimeoutExpired(argv, 15)

    monkeypatch.setattr(desktop, "_run", fail)
    desktop.notify("hi")

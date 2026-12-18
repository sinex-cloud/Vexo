"""Questions from Claude: answers, chatter, and the wait."""

import pytest
from helpers import DaemonRig


def _asking(reply="Send it?"):
    jobs = []
    r = DaemonRig(reply, handled=False, submit=jobs.append)
    r.hear("Hey Vexo, reply to Sam")
    jobs.pop()()  # Claude answers with the question
    return r, jobs


def test_answers_to_a_question_get_the_follow_up_voice_check():
    """Your voice opened the window and the code lock still needs your yes for risky actions, so a short
    answer is judged like any follow-up (a strict check rejected half of the real yes answers)."""
    asked = []
    r = DaemonRig("Send it?")
    owner = lambda follow_up=False: asked.append(follow_up) or True
    r.daemon.hear("Hey Vexo, reply to Sam", owner)
    r.now = 2
    r.daemon.hear("yes", owner)
    assert asked == [False, True]


def test_answer_spoken_before_the_question_does_not_count():
    jobs = []
    r = DaemonRig("Send it?", submit=jobs.append)
    r.hear("Hey Vexo, reply to Sam")
    r.now = 10
    jobs.pop()()  # the question arrives
    r.daemon.hear("yeah sure", lambda follow_up=False: True, spoken_at=9)
    assert jobs == [] and r.daemon.pending


def test_question_without_final_question_mark_still_expires():
    r = DaemonRig("Send it? (yes/no)")
    r.hear("Hey Vexo, reply to Sam")
    r.now = 60
    r.hear("Hey Vexo, yes")
    assert "<reset>" in r.agent.log


@pytest.mark.parametrize("reply,asks", [
    ("Send it?", True), ("Close it without saving?", True), ("Send it? (yes/no)", True),
    ('Copilot replied: "Hello! What are we working on?" It used the MAI model.', False),
    ("Done. Anything else?", True), ("I closed it.", False),
])
def test_only_a_reply_that_ends_in_a_question_waits_for_an_answer(reply, asks):
    from vexo.daemon import is_question

    assert is_question(reply) is asks


def test_other_speech_with_a_weak_voice_match_is_still_ignored():
    r = DaemonRig()
    r.hear("Hey Vexo, close this")
    r.ran.clear()
    r.daemon.hear("close the browser", lambda follow_up=False: False, spoken_at=r.now)
    assert r.ran == [] and r.daemon.mode() == "listening"


def test_claude_saying_ignore_shows_nothing_and_the_question_stays_open():
    r, jobs = _asking()
    r.agent.reply = "IGNORE"
    r.notes.clear()
    r.hear("so anyway my brother said")
    jobs.pop()()
    assert r.notes == [] and r.daemon.pending and r.daemon.mode() == "asking"


def test_a_long_sentence_is_not_an_answer_but_yes_is():
    r, jobs = _asking()
    r.agent.log.clear()
    r.hear("so I was telling him about the game we watched yesterday evening")
    assert r.agent.log == [] and not jobs
    r.hear("yes")
    assert len(jobs) == 1


def test_a_long_sentence_with_the_wake_phrase_is_still_heard():
    r, jobs = _asking()
    r.hear("Hey Vexo, actually send it to Sam and also copy Lea on the email please")
    assert len(jobs) == 1


def test_the_wait_for_an_answer_is_shorter_than_the_normal_window():
    r, _ = _asking()
    assert r.daemon.open_until == r.now + 10
    r2 = DaemonRig("done", handled=False, submit=lambda f: f())
    r2.hear("Hey Vexo, find the video")
    assert r2.daemon.open_until == r2.now + 20


def test_your_yes_is_recorded_for_the_window_that_is_focused_when_you_say_it(monkeypatch):
    from vexo import desktop, safety

    monkeypatch.setattr(desktop, "active_address", lambda: "0xaa")
    r = DaemonRig("Close the Files window?")
    r.hear("Hey Vexo, get rid of this window")
    r.now = 2
    r.hear("yes")
    assert safety.consume(window="0xbb") is False  # recorded for 0xaa, so it does not close 0xbb


def test_your_yes_also_records_the_question_it_answered(monkeypatch):
    import json

    from vexo import desktop, safety

    monkeypatch.setattr(desktop, "active_address", lambda: "0xaa")
    r = DaemonRig("Close the Files window?")
    r.hear("Hey Vexo, get rid of this window")
    r.now = 2
    r.hear("yes")
    assert json.loads(safety.approval_file().read_text())["question"] == "Close the Files window?"

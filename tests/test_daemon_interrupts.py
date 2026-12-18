"""Stopping and steering: stop words, the stop shortcut, a new request replacing the old one."""

import pytest
from helpers import DaemonRig

from vexo import fastlane


def test_stop_closes_the_window():
    jobs = []
    r = DaemonRig(submit=jobs.append)
    r.hear("Hey Vexo, reply to Sam")
    r.hear("stop")
    jobs.pop()()
    r.hear("close this")
    assert r.ran == []


def test_stop_cancels_the_sleep_message():
    r = DaemonRig()
    r.hear("Hey Vexo, close this")
    r.hear("stop")
    assert r.timers[-1].cancelled


@pytest.mark.parametrize("said", [
    "Go to sleep.", "sleep", "That's all.", "That's it", "Never mind.", "Nevermind", "Cancel", "That's enough.",
    "Thanks.", "Thank you.", "Thank you, Vexo.", "Goodbye", "Bye", "Okay, stop.", "Stop, Vexo.", "Be quiet",
])
def test_ways_to_say_stop(said):
    assert fastlane.match(said) == fastlane.Action("stop")


@pytest.mark.parametrize("said", ["Thanks for the update on Sam", "Sleep mode settings", "Cancel the order and email Sam"])
def test_longer_sentences_are_not_stop(said):
    assert fastlane.match(said) is None


def test_stop_works_when_the_voice_match_is_weak_and_it_sleeps_at_once():
    r = DaemonRig()
    r.hear("Hey Vexo, close this")
    r.daemon.hear("Stop!", lambda follow_up=False: False, spoken_at=r.now)  # the voice check says "not you"
    assert r.daemon.mode() == "sleeping"


def test_a_new_request_while_working_replaces_the_old_one():
    jobs = []
    r = DaemonRig("Opened it", handled=False, submit=jobs.append)
    r.hear("Hey Vexo, open the chess site")
    r.hear("Hey Vexo, no, open the other one")
    assert r.agent.log == ["<stop>"] and len(jobs) == 2  # the old process is killed
    old, new = jobs
    new()  # the new request answers
    assert 'open the chess site' in r.agent.log[1] and 'open the other one' in r.agent.log[1]
    assert r.notes == ["Opened it"] and r.daemon.mode() == "listening"
    r.notes.clear()
    old()  # the cancelled one finishes late: nothing shown, nothing changed
    assert r.notes == [] and not r.daemon.busy


def test_a_cancelled_request_finishing_late_does_not_end_the_new_one():
    jobs = []
    r = DaemonRig("done", handled=False, submit=jobs.append)
    r.hear("Hey Vexo, open the chess site")
    r.hear("Hey Vexo, open the other one")
    jobs[0]()  # old finishes first
    assert r.daemon.busy and r.daemon.mode() == "working"  # still working on the new one


def test_stop_while_working_sleeps_at_once_and_the_late_answer_is_silent():
    jobs = []
    r = DaemonRig("done", handled=False, submit=jobs.append)
    r.hear("Hey Vexo, open the chess site")
    r.hear("stop")
    assert r.daemon.mode() == "sleeping"
    jobs.pop()()
    assert r.notes == [] and r.daemon.mode() == "sleeping"


def test_the_stop_shortcut_puts_it_to_sleep():
    jobs = []
    r = DaemonRig(handled=False, submit=jobs.append)
    r.hear("Hey Vexo, open the chess site")
    r.daemon.stop_now()
    assert r.daemon.mode() == "sleeping" and r.agent.log == ["<stop>"]

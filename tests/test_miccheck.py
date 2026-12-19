"""`vexo mic-check` reports what Vexo would have done with each "Hey Vexo", and what to change."""

import numpy as np
import pytest

from vexo import cli, miccheck, speech, wake
from vexo.config import settings


def tone(peak=3000):
    return (np.ones(16000) * peak).astype(np.int16)


@pytest.fixture
def scores(monkeypatch):
    """voice_score() answers from a list, one per call."""
    values = []
    monkeypatch.setattr(wake, "voice_score", lambda pcm: values.pop(0))
    return values


def test_a_heard_wake_with_a_good_voice_score_wakes(scores):
    scores.append(0.55)
    a = miccheck.listen(tone(), lambda pcm: "Hey Vexo.")
    assert a.woke and miccheck.verdict(a) == "woke (voice 0.55)"


def test_the_wrong_words_miss_and_say_what_was_heard(scores):
    scores.append(0.55)
    a = miccheck.listen(tone(), lambda pcm: "A vet so.")
    assert not a.woke and "heard 'A vet so.'" in miccheck.verdict(a)


def test_a_low_voice_score_misses_and_says_the_numbers(scores):
    scores.append(0.21)
    a = miccheck.listen(tone(), lambda pcm: "Hey Vexo")
    assert not a.woke
    assert miccheck.verdict(a) == f"missed: your voice scored 0.21, it needed {settings['short_wake_threshold']:.2f}"


def test_with_no_voice_enrolled_the_words_alone_wake(scores):
    scores.append(None)
    assert miccheck.listen(tone(), lambda pcm: "Hey Vexo").woke


def test_advice_suggests_a_lower_threshold_from_the_measured_scores(scores):
    scores.extend([0.27, 0.45, 0.5, 0.52])
    attempts = [miccheck.listen(tone(), lambda pcm: "Hey Vexo") for _ in range(4)]
    assert any("short_wake_threshold = 0.25" in line for line in miccheck.advice(attempts))


def test_advice_never_suggests_a_threshold_that_lets_strangers_in(scores):
    scores.extend([0.05, 0.5, 0.5])
    attempts = [miccheck.listen(tone(), lambda pcm: "Hey Vexo") for _ in range(3)]
    suggested = [line for line in miccheck.advice(attempts) if "short_wake_threshold" in line]
    assert suggested and f"= {miccheck.MIN_SUGGESTION}" in suggested[0]


def test_advice_is_empty_when_everything_woke(scores):
    scores.extend([0.5, 0.55, 0.6])
    assert miccheck.advice([miccheck.listen(tone(), lambda pcm: "Hey Vexo") for _ in range(3)]) == []


def test_advice_says_when_the_sound_clips_or_is_too_quiet(scores):
    scores.extend([0.5, 0.5])
    loud = miccheck.listen(np.full(16000, 32767, np.int16), lambda pcm: "Hey Vexo")
    quiet = miccheck.listen(tone(20), lambda pcm: "Hey Vexo")
    assert any("Lower the microphone" in line for line in miccheck.advice([loud]))
    assert any("very quiet" in line for line in miccheck.advice([quiet]))


def test_run_counts_the_wakes_and_survives_a_silent_round(scores):
    scores.append(0.5)
    audio = iter([tone(), None])
    said = []
    attempts = miccheck.run(lambda s: next(audio), lambda pcm: "Hey Vexo", rounds=2, say=said.append)
    assert len(attempts) == 1 and "1 of 2 would have woken Vexo." in said[-1]
    assert "  missed: nothing heard" in said


def test_the_command_loads_the_models_then_runs_the_check(monkeypatch):
    monkeypatch.setattr(speech, "load", lambda: None)
    monkeypatch.setattr(wake, "embed", lambda pcm: None)
    monkeypatch.setattr(wake, "from_the_microphone", lambda: "recorder")
    ran = []
    monkeypatch.setattr(miccheck, "run", lambda record, transcribe: ran.append((record, transcribe)))
    cli.main(["mic-check"])
    assert ran == [("recorder", speech.transcribe)]


def test_misheard_lists_each_short_wrong_spelling_once():
    attempts = [miccheck.Attempt("so snack", False, 0.5, 0.35, -20, False),
                miccheck.Attempt("so snack", False, 0.5, 0.35, -20, False),
                miccheck.Attempt("Hey Vexo", True, 0.5, 0.35, -20, False),
                miccheck.Attempt("a very long sentence about something else", False, 0.5, 0.35, -20, False),
                miccheck.Attempt("", False, None, 0.35, -20, False)]
    assert miccheck.misheard(attempts) == ["so snack"]

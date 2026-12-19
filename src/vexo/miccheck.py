"""`vexo mic-check`: say "Hey Vexo" a few times and see how often it would have woken, and why not when it missed."""

from typing import NamedTuple

import numpy as np

from vexo import wake
from vexo.config import settings

ROUNDS = 10
MIN_SUGGESTION = 0.25  # below this a stranger's voice starts to pass
TOO_QUIET_DB = -30


class Attempt(NamedTuple):
    heard: str  # what the speech model wrote
    named: bool  # the words were taken as "Hey Vexo"
    score: float | None  # the voice check, None if no voice is enrolled or nothing was heard
    needed: float  # the score it needed
    peak_db: float
    clipped: bool

    @property
    def woke(self) -> bool:
        return self.named and (self.score is None or self.score >= self.needed)


def listen(pcm, transcribe) -> Attempt:
    """What Vexo would have made of this audio."""
    heard = transcribe(pcm)
    loud = np.abs(pcm.astype(np.int32))
    peak = max(int(loud.max()), 1)
    return Attempt(heard, wake.strip_wake(heard) is not None, wake.voice_score(pcm), wake.wake_threshold(heard),
                   float(20 * np.log10(peak / 32768)), bool((loud >= 32700).mean() > 0.01))


def verdict(a: Attempt) -> str:
    if not a.named:
        return f"missed: the speech model heard {a.heard!r}" if a.heard else "missed: nothing heard"
    if not a.woke:
        return f"missed: your voice scored {a.score:.2f}, it needed {a.needed:.2f}"
    return "woke" if a.score is None else f"woke (voice {a.score:.2f})"


def advice(attempts: list[Attempt]) -> list[str]:
    """What to change, from what was measured. Empty when nothing needs changing."""
    lines = []
    by_voice = [a for a in attempts if a.named and not a.woke]
    scores = [a.score for a in attempts if a.named and a.score is not None]
    if by_voice and len(scores) >= 3:
        wanted = max(MIN_SUGGESTION, int((min(scores) - 0.02) * 100) / 100)
        if wanted < settings["short_wake_threshold"]:
            lines.append(f"Your voice scored as low as {min(scores):.2f}. Try short_wake_threshold = {wanted} in the "
                         "config. A lower number lets other voices through more easily.")
        if len(by_voice) > len(attempts) / 2:
            lines.append("Most misses are the voice check. Run 'vexo enroll' again, in the place and at the "
                         "distance you really use it.")
    if any(a.clipped for a in attempts):
        lines.append("The sound clipped. Lower the microphone volume.")
    if sorted(a.peak_db for a in attempts)[len(attempts) // 2] < TOO_QUIET_DB:
        lines.append("The sound is very quiet. Raise the microphone volume or move closer.")
    return lines


def run(record, transcribe, rounds: int = ROUNDS, say=print) -> list[Attempt]:
    """Ask for `rounds` wakes. record() gives audio or None; transcribe(pcm) gives text."""
    attempts = []
    for n in range(1, rounds + 1):
        say(f"{n}/{rounds} say: Hey Vexo")
        if (pcm := record("Hey Vexo")) is None:
            say("  missed: nothing heard")
            continue
        attempts.append(attempt := listen(pcm, transcribe))
        say(f"  {verdict(attempt)}")
    woke = sum(a.woke for a in attempts)
    say(f"\n{woke} of {rounds} would have woken Vexo.")
    for line in advice(attempts):
        say(line)
    return attempts


def misheard(attempts: list[Attempt]) -> list[str]:
    """What the speech model wrote, when you said "Hey Vexo" and it was not taken as that: short phrases, each once."""
    seen = []
    for a in attempts:
        text = a.heard.strip()
        if not a.named and text and len(text.split()) <= 3 and text not in seen:
            seen.append(text)
    return seen

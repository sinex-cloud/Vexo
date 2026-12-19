"""Whatever Whisper or a stranger's voice produces, the text handling must not crash and must not hang."""

import random
import string
import time

import pytest

from vexo import commands, fastlane, safety, speech, wake

WORDS = ["open", "close", "the", "workspace", "three", "scroll", "type", "press", "control", "new", "tab", "search", "for",
         "google", "volume", "up", "move", "this", "to", "vexo", "hey", "stop", "yes", "that", "as", "all",
         "of", "next", "previous", "window", "float", "lock", "and", "then", "brightness", "page", "down", "bar"]
SYMBOLS = string.punctuation + " \t\né中\U0001f600\x00"


def sentences(count: int, seed: int):
    rng = random.Random(seed)
    for _ in range(count):
        kind = rng.random()
        if kind < 0.4:
            yield " ".join(rng.choice(WORDS) for _ in range(rng.randint(0, 12)))
        elif kind < 0.7:
            yield "".join(rng.choice(string.ascii_letters + SYMBOLS) for _ in range(rng.randint(0, 60)))
        else:
            yield "".join(rng.choice(WORDS + list(SYMBOLS)) + rng.choice(["", " ", ", "]) for _ in range(rng.randint(0, 20)))


HANDLERS = [fastlane.match, fastlane.match_all, wake.strip_wake, speech.clean, speech.unfinished, commands.normalize,
            safety.is_yes, safety.risky_keys, fastlane.reserved]


@pytest.mark.parametrize("handler", HANDLERS, ids=lambda h: h.__name__)
def test_random_text_never_crashes_a_handler(handler):
    for text in sentences(1500, seed=7):
        handler(text)  # must not raise


@pytest.mark.parametrize("handler", HANDLERS, ids=lambda h: h.__name__)
@pytest.mark.parametrize("text", [
    "a " * 4000, "open " * 2000, "workspace " * 1500, "." * 8000, "," * 8000, " " * 8000,
    "hey vexo " * 1500, "open the " + "very " * 2000 + "thing", "(" * 3000,
])
def test_long_hostile_text_does_not_hang_a_handler(handler, text):
    started = time.monotonic()
    handler(text)
    assert time.monotonic() - started < 1.0, f"{handler.__name__} took too long on {text[:20]!r}"

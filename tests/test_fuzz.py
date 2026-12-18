"""Random and hostile text must never crash the text logic that runs on every sentence you say.

Seeded, so a failure repeats. The output is not checked, only that nothing raises and the types hold."""

import random
import string

from vexo import fastlane, speech, wake
from vexo.daemon import is_question

WORDS = ["vexo", "hey", "open", "the", "browser", "workspace", "two", "3", "close", "scroll", "down", "volume",
         "up", "stop", "yes", "no", "type", "press", "control", "alt", "enter", "fullscreen", "move", "to", "and",
         "remember", "that", "as", "?", "...", ",", "!", "the,", "Vexo,", "ok.", "um", "uh", "what", "should", "I"]
JUNK = ["", " ", "\n", "\t", "\x00", "é", "日本語", "🙂", "a" * 5000, "'" * 50, "\\", "%s", "{}", "<b>", ";rm -rf /",
        "$(id)", "workspace 99999999999999999999", "workspace -1", "volume 1e9", "scroll " + "down " * 500]


def _texts(n=4000, seed=7):
    rng = random.Random(seed)
    for _ in range(n):
        kind = rng.random()
        if kind < 0.5:
            yield " ".join(rng.choice(WORDS) for _ in range(rng.randint(0, 12)))
        elif kind < 0.8:
            yield "".join(rng.choice(string.printable) for _ in range(rng.randint(0, 80)))
        else:
            yield rng.choice(JUNK) + rng.choice(WORDS) + rng.choice(JUNK)


def test_the_text_logic_never_crashes_on_random_or_hostile_text():
    for text in _texts():
        action = fastlane.match(text)
        assert action is None or action.name
        stripped = wake.strip_wake(text)
        assert stripped is None or isinstance(stripped, str)
        assert isinstance(speech.unfinished(text), bool)
        assert isinstance(speech.clean(text), str)
        assert isinstance(is_question(text), bool)


def test_a_workspace_command_never_gets_an_odd_number():
    for text in ["workspace 99999999999999999999", "volume 1e9", "workspace -1"]:
        action = fastlane.match(text)
        assert action is None or not action.arg.lstrip("-").isdigit() or 1 <= int(action.arg) <= 10

"""Does attaching the screen to the request save a model turn, and what does it cost in tokens?

    uv run python bench/turns.py [rounds]

Sends harmless read-only questions to Claude (your plan is used), with and without the screen attached.
It only asks about the screen. It never clicks or types."""

import statistics
import sys

from vexo import desktop
from vexo.config import settings
from vexo.providers.claude_cli import Claude, command

QUESTIONS = [
    "Which app is in the foreground? Answer in three words.",
    "Which workspace is the focused window on? Answer with the number only.",
    "Is a browser open? Answer yes or no.",
    "What is the title of the focused window? Answer in five words.",
    "What is the main background colour of the focused window? One word.",
    "Is there a text cursor or an input box visible on the screen? Answer yes or no.",
]


def run(attach: bool, rounds: int) -> dict:
    settings["attach_screen"] = attach
    claude = Claude(command())
    claude.look = desktop.look if attach else None
    claude.ask("Answer with the single word: ready")  # start the process and warm the cache; not measured
    rows = []
    for question in QUESTIONS[:rounds]:
        answer = claude.ask(question)
        usage = claude.last.get("usage") or {}
        tokens = sum(usage.get(k, 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        rows.append((claude.last["seconds"], claude.last["turns"], tokens, answer))
    claude.stop()
    return {"seconds": [r[0] for r in rows], "turns": [r[1] for r in rows],
            "input_tokens": [r[2] for r in rows], "answers": [r[3] for r in rows]}


if __name__ == "__main__":
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else len(QUESTIONS)
    for attach in (False, True):
        r = run(attach, rounds)
        seconds = [round(s, 1) for s in r["seconds"]]
        print(f"attach_screen={attach}: median {statistics.median(r['seconds']):.1f}s  seconds={seconds}  "
              f"model turns={r['turns']}  input tokens={r['input_tokens']}")
        print("   answers:", [a[:40] for a in r["answers"]])

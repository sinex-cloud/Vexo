"""When does Claude's first action become visible: while it writes, or only after its whole turn?

    uv run python bench/stream.py

Sends two harmless read-only requests (list windows, then take a screenshot) with --include-partial-messages
and prints when each event arrives. Your Claude plan is used. It never clicks or types."""

import json
import subprocess
import time

from vexo.config import DATA_DIR
from vexo.providers.claude_cli import command, environment

REQUEST = "List the open windows, then take a screenshot, then say done in one word."


def run() -> None:
    argv = command()
    argv.insert(argv.index("--verbose"), "--include-partial-messages")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                            env=environment(), cwd=DATA_DIR, start_new_session=True)

    def send(text: str) -> None:
        proc.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": text}}) + "\n")

    send("Answer with the single word: ready")  # warm-up, not measured
    proc.stdin.flush()
    for line in proc.stdout:
        if json.loads(line).get("type") == "result":
            break
    start = time.monotonic()
    send(REQUEST)
    proc.stdin.flush()
    for line in proc.stdout:
        event, t = json.loads(line), time.monotonic() - start
        kind = event.get("type")
        if kind == "stream_event":
            inner = event["event"]
            block = inner.get("content_block") or {}
            if inner.get("type") == "content_block_start":
                print(f"{t:5.2f}s  starts   {block.get('type')} {block.get('name', '')}")
            elif inner.get("type") == "content_block_stop":
                print(f"{t:5.2f}s  finished a content block")
        elif kind == "assistant":
            for block in event["message"]["content"]:
                print(f"{t:5.2f}s  ASSISTANT MESSAGE {block.get('type')} {block.get('name', '')}")
        elif kind == "user":
            print(f"{t:5.2f}s  tool result delivered")
        elif kind == "result":
            print(f"{t:5.2f}s  RESULT turns={event.get('num_turns')}")
            break
    proc.stdin.close()
    proc.terminate()


if __name__ == "__main__":
    run()

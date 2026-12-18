"""Stands in for the claude CLI: one JSON line in, one result out."""

import json
import sys
import time

for line in sys.stdin:
    text = json.loads(line)["message"]["content"]
    if isinstance(text, list):  # a screenshot and the request were sent together
        text = "[with screen] " + next(b["text"] for b in text if b["type"] == "text")
    if "hang" in sys.argv:
        time.sleep(30)
    print(json.dumps({"type": "system"}), flush=True)
    if "tools" in sys.argv:
        use = {"type": "tool_use", "name": "mcp__vexo__open_app", "input": {"name": "firefox"}}
        print(json.dumps({"type": "assistant", "message": {"content": [use]}}), flush=True)
    print(json.dumps({"type": "result", "is_error": "limit" in sys.argv, "result": f"ok: {text}"}), flush=True)

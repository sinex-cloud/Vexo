"""Stands in for the claude CLI: one JSON line in, one result out."""

import json
import sys
import time

for line in sys.stdin:
    text = json.loads(line)["message"]["content"]
    if "hang" in sys.argv:
        time.sleep(30)
    print(json.dumps({"type": "system"}), flush=True)
    print(json.dumps({"type": "result", "is_error": "limit" in sys.argv, "result": f"ok: {text}"}), flush=True)

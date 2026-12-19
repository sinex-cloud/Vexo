"""How long do commands take on your own machine, from your own service log?

    journalctl --user -u vexo --no-pager | uv run python bench/latency.py

Reads the "done 0.2s after you stopped" lines (commands Vexo ran itself) and the "the AI took 2.1s (3.0s since you
stopped)" lines (everything the AI did), and prints the median and the slowest tenth of each."""

import re
import statistics
import sys


def quantile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(share * len(ordered)))]


def parse(lines) -> dict[str, list[float]]:
    found = {"fast": [], "ai": []}
    for line in lines:
        if m := re.search(r"done ([\d.]+)s after you stopped", line):
            found["fast"].append(float(m[1]))
        elif m := re.search(r"(?:claude|the AI) took [\d.]+s \(([\d.]+)s since you stopped\)", line):
            found["ai"].append(float(m[1]))
    return found


def main() -> None:
    found = parse(sys.stdin)
    print(f"{'':28}{'count':>6}{'median':>8}{'slowest 10%':>13}")
    for name, label in (("fast", "Vexo ran it (no AI)"), ("ai", "the AI ran it")):
        if values := found[name]:
            print(f"{label:28}{len(values):>6}{statistics.median(values):>7.1f}s{quantile(values, 0.9):>12.1f}s")
        else:
            print(f"{label:28}{0:>6}   none in this log")


if __name__ == "__main__":
    main()

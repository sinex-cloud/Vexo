"""bench/latency.py reads the service log the way the log is written."""

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("latency", Path(__file__).parent.parent / "bench" / "latency.py")
latency = importlib.util.module_from_spec(spec)
spec.loader.exec_module(latency)

LOG = """vexo: voice match 0.59, level -15 dB
vexo: done 0.2s after you stopped
vexo: done 0.4s after you stopped
vexo: claude took 4.7s (5.8s since you stopped)
vexo: the AI took 1.0s (2.0s since you stopped)
vexo: Ready
""".splitlines()


def test_fast_and_ai_times_are_told_apart():
    found = latency.parse(LOG)
    assert found == {"fast": [0.2, 0.4], "ai": [5.8, 2.0]}


def test_quantile_of_one_value_is_that_value():
    assert latency.quantile([3.0], 0.9) == 3.0 and latency.quantile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.9) == 10

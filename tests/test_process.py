"""Starting and running outside programs."""

import time

import pytest

from vexo import errors, process


def test_start_runs_a_program_without_waiting_for_it(tmp_path):
    marker = tmp_path / "ran"
    process.start(["touch", str(marker)])
    for _ in range(50):
        if marker.exists():
            break
        time.sleep(0.05)
    assert marker.exists()


def test_start_does_not_use_a_shell(tmp_path):
    marker = tmp_path / "ran"
    process.start(["echo", f"hello; touch {marker}"])
    time.sleep(0.3)
    assert not marker.exists()


def test_start_of_a_missing_program_names_it():
    with pytest.raises(errors.ToolMissing, match="no-such-program-xyz"):
        process.start(["no-such-program-xyz"])

"""install.sh: valid shell, and a dry run changes nothing."""

import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "install.sh"


def test_the_script_is_valid_shell():
    assert subprocess.run(["bash", "-n", str(SCRIPT)]).returncode == 0


def test_a_dry_run_only_prints_the_install_command(tmp_path):
    uv = tmp_path / "uv"
    uv.write_text("#!/bin/sh\necho UV-WAS-RUN >&2\nexit 9\n")
    uv.chmod(0o755)
    done = subprocess.run(["bash", str(SCRIPT), "--dry-run"], capture_output=True, text=True,
                          env={"PATH": f"{tmp_path}:/usr/bin:/bin"})
    assert done.returncode == 0
    assert "would run: uv tool install git+https://github.com/sinex-cloud/Vexo" in done.stdout
    assert "UV-WAS-RUN" not in done.stderr


def test_without_uv_it_says_where_to_get_it(tmp_path):
    done = subprocess.run(["/usr/bin/bash", str(SCRIPT)], capture_output=True, text=True, env={"PATH": str(tmp_path)})
    assert done.returncode == 1 and "uv is not installed" in done.stderr


def _bin(tmp_path, *names):
    for name in names:
        tool = tmp_path / name
        tool.write_text("#!/bin/sh\nexit 0\n")
        tool.chmod(0o755)


def _dry_run(tmp_path):
    done = subprocess.run(["/usr/bin/bash", str(SCRIPT), "--dry-run"], capture_output=True, text=True,
                          env={"PATH": str(tmp_path)})
    assert done.returncode == 0
    return done.stdout


CORE = ("uv", "grim", "wtype", "ydotool", "pw-record", "wpctl")


def test_sway_is_as_good_as_hyprland_for_the_install_check(tmp_path):
    _bin(tmp_path, *CORE, "swaymsg")
    assert "missing" not in _dry_run(tmp_path)


def test_a_machine_with_no_supported_compositor_is_told_so(tmp_path):
    _bin(tmp_path, *CORE)
    assert "hyprctl or swaymsg" in _dry_run(tmp_path)


def test_the_gpu_option_installs_with_the_nvidia_libraries(tmp_path):
    uv = tmp_path / "uv"
    uv.write_text("#!/bin/sh\nexit 9\n")
    uv.chmod(0o755)
    done = subprocess.run(["bash", str(SCRIPT), "--gpu", "--dry-run"], capture_output=True, text=True,
                          env={"PATH": f"{tmp_path}:/usr/bin:/bin"})
    assert done.returncode == 0
    assert 'would run: uv tool install vexo-assistant[gpu] @ git+https://github.com/sinex-cloud/Vexo' in done.stdout

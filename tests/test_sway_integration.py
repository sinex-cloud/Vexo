"""The Sway backend against a real Sway, headless and in its own runtime directory, so no screen is touched.

Skipped where sway and foot are not installed (CI, most machines)."""

import os
import shutil
import subprocess
import time

import pytest

from vexo import compositor, desktop
from vexo.compositor import sway

_REAL_ACTIVE_ADDRESS = desktop.active_address  # the shared fixtures replace it in every test

pytestmark = pytest.mark.skipif(not (shutil.which("sway") and shutil.which("foot")), reason="needs sway and foot")


def _until(check, seconds=8.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if result := check():
            return result
        time.sleep(0.1)
    raise AssertionError("timed out")


@pytest.fixture
def session(tmp_path, monkeypatch):
    run = tmp_path / "run"
    run.mkdir(mode=0o700)
    config = tmp_path / "config"
    config.write_text("")
    env = {**os.environ, "XDG_RUNTIME_DIR": str(run), "WLR_BACKENDS": "headless", "WLR_LIBINPUT_NO_DEVICES": "1",
           "WLR_RENDERER": "pixman"}
    env.pop("WAYLAND_DISPLAY", None)
    env.pop("SWAYSOCK", None)
    env.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
    server = subprocess.Popen(["sway", "-c", str(config)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    children = []
    try:
        sock = _until(lambda: next(iter(run.glob("sway-ipc.*.sock")), None))
        monkeypatch.setenv("SWAYSOCK", str(sock))
        monkeypatch.setattr(compositor, "_chosen", sway)
        _until(lambda: subprocess.run(["swaymsg", "-t", "get_version"], env={**env, "SWAYSOCK": str(sock)},
                                      capture_output=True).returncode == 0)

        def launch(app_id: str):
            children.append(subprocess.Popen(["foot", "-a", app_id, "-T", f"title {app_id}", "sleep", "600"],
                                             env={**env, "WAYLAND_DISPLAY": "wayland-1"},
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            return _until(lambda: next((w for w in sway.windows() if w["class"] == app_id), None))

        yield launch
    finally:
        for child in children:
            child.terminate()
        server.terminate()
        server.wait(timeout=10)


def test_windows_come_back_with_class_title_and_workspace(session):
    one = session("vexo-one")
    assert one["title"] == "title vexo-one" and one["workspace"]["name"] == "1"
    assert one["size"][0] > 0 and one["address"].isdigit()


def test_the_newest_window_is_focused_and_focus_can_move(session):
    one = session("vexo-one")
    two = session("vexo-two")
    assert sway.active()["address"] == two["address"]
    sway.focus_window(one["address"])
    assert _until(lambda: sway.active().get("address") == one["address"])


def test_workspaces_switch_and_a_window_moves_between_them(session):
    one = session("vexo-one")
    sway.move_to_workspace(2)
    moved = _until(
        lambda: next((w for w in sway.windows() if w["address"] == one["address"] and w["workspace"]["id"] == 2), None)
    )
    assert moved["workspace"]["name"] == "2"
    sway.focus_workspace(1)
    sway.focus_workspace(2)
    assert sway.active()["address"] == one["address"]


def test_closing_removes_the_window(session):
    one = session("vexo-one")
    sway.close_window()
    _until(lambda: not any(w["address"] == one["address"] for w in sway.windows()))


def test_fullscreen_direction_and_cursor_are_accepted(session):
    session("vexo-one")
    sway.fullscreen()
    sway.fullscreen()
    sway.focus_direction("l")
    sway.move_cursor_to(10, 10)
    assert sway.monitor()["name"].startswith("HEADLESS")


def test_a_refused_command_is_an_error(session):
    session("vexo-one")
    with pytest.raises(RuntimeError, match="swaymsg"):
        sway.focus_window("999999")


def test_fast_commands_move_a_window_between_workspaces_on_sway(session):
    """The whole path: spoken text, fast lane, desktop facade, Sway backend, a real compositor."""
    from vexo import fastlane

    one = session("vexo-one")
    assert fastlane.execute(fastlane.match("move this to workspace three"))
    moved = _until(
        lambda: next((w for w in sway.windows() if w["address"] == one["address"] and w["workspace"]["id"] == 3), None)
    )
    assert moved["workspace"]["name"] == "3"
    assert fastlane.execute(fastlane.match("workspace one"))
    assert fastlane.execute(fastlane.match("workspace three"))
    assert sway.active()["address"] == one["address"]


def test_the_facade_knows_the_focused_window_and_whether_it_is_a_terminal(session, monkeypatch):
    monkeypatch.setattr(desktop, "active_address", _REAL_ACTIVE_ADDRESS)
    editor = session("vexo-editor")
    assert desktop.active_address() == editor["address"] and desktop.in_terminal() is False
    terminal = session("foot")
    assert desktop.active_address() == terminal["address"] and desktop.in_terminal() is True


def test_a_real_screenshot_comes_back_as_a_jpeg(session, monkeypatch, tmp_path):
    session("vexo-one")
    run = next(tmp_path.glob("run"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(run))
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    picture = desktop.screenshot()
    assert picture[:2] == b"\xff\xd8" and len(picture) > 1000


def test_the_doctor_reports_the_real_sway_and_its_version(session, monkeypatch):
    from vexo import doctor

    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
    [check] = doctor._compositor()
    assert check.status == doctor.OK and check.detail.startswith("sway, ") and check.detail[-1].isdigit()


def test_close_window_closes_the_focused_window_on_a_real_compositor(session, monkeypatch):
    """The AI's close_window tool against a real compositor: no question, the window goes."""
    from vexo import tools

    monkeypatch.setattr(desktop, "active_address", _REAL_ACTIVE_ADDRESS)
    victim = session("vexo-victim")
    assert tools.close_window() == "closed"
    _until(lambda: not any(w["address"] == victim["address"] for w in sway.windows()))

def test_window_actions_run_on_a_real_compositor(session):
    session("vexo-one")
    session("vexo-two")
    for op in ("float_on", "float_off", "float_toggle", "float_toggle", "previous_window", "next_window"):
        assert sway.window_op(op) is True, op
    assert sway.window_op("maximize") is False  # sway has none: the AI takes it


def test_next_workspace_goes_to_the_next_number_even_when_it_is_empty(session):
    session("vexo-one")
    assert sway.current_workspace() == 1
    assert desktop.window_op("next_workspace") is True
    assert _until(lambda: sway.current_workspace() == 2)
    assert desktop.window_op("previous_workspace") is True and _until(lambda: sway.current_workspace() == 1)
    assert desktop.window_op("previous_workspace") is True and _until(lambda: sway.current_workspace() == 10)

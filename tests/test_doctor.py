"""`vexo doctor`: what it checks and how it reports."""

import json
import os
import subprocess
import sys

from vexo import doctor


def test_doctor_marks_a_missing_required_tool_as_fail(monkeypatch):
    monkeypatch.setattr(doctor, "_which", lambda tool: None if tool == "grim" else "/usr/bin/" + tool)
    check = doctor._tool("grim", "screenshots")
    assert check.status == doctor.FAIL and "pacman -S grim" in check.fix


def test_doctor_missing_optional_tool_is_only_a_warning(monkeypatch):
    monkeypatch.setattr(doctor, "_which", lambda tool: None)
    assert doctor._tool("notify-send", "popups", required=False).status == doctor.WARN


def test_doctor_never_prints_the_account_email(monkeypatch):
    monkeypatch.setattr(doctor, "_which", lambda tool: "/usr/bin/claude")
    out = json.dumps({"loggedIn": True, "email": "someone@example.com", "authMethod": "claude.ai"})
    monkeypatch.setattr(doctor, "_run", lambda argv, timeout=10: subprocess.CompletedProcess(argv, 0, out, ""))
    checks = doctor._claude()
    assert checks[0].status == doctor.OK and "example.com" not in str(checks)


def test_doctor_not_logged_in_is_a_failure(monkeypatch):
    monkeypatch.setattr(doctor, "_which", lambda tool: "/usr/bin/claude")
    monkeypatch.setattr(doctor, "_run", lambda argv, timeout=10: subprocess.CompletedProcess(argv, 1, '{"loggedIn": false}', ""))
    assert doctor._claude()[0].status == doctor.FAIL


def test_doctor_unreadable_login_state_is_a_warning(monkeypatch):
    monkeypatch.setattr(doctor, "_which", lambda tool: "/usr/bin/claude")
    monkeypatch.setattr(doctor, "_run", lambda argv, timeout=10: subprocess.CompletedProcess(argv, 0, "not json", ""))
    assert doctor._claude()[0].status == doctor.WARN


def test_doctor_python_version_is_checked():
    assert doctor._python().status in (doctor.OK, doctor.FAIL)
    assert (doctor._python().status == doctor.OK) == ((3, 12) <= sys.version_info[:2] < (3, 14))


def test_report_exit_code_follows_failures(capsys):
    ok = [doctor.Check("a", doctor.OK, "fine")]
    warn = [doctor.Check("b", doctor.WARN, "meh", "do x")]
    fail = [doctor.Check("c", doctor.FAIL, "broken", "do y")]
    assert doctor.report(ok) == 0 and doctor.report(warn) == 0 and doctor.report(fail) == 1
    out = capsys.readouterr().out
    assert "Everything is ready" in out and "fix: do y" in out


def test_report_json_is_valid(capsys):
    doctor.report([doctor.Check("a", doctor.OK, "fine")], as_json=True)
    assert json.loads(capsys.readouterr().out)[0]["name"] == "a"


def test_doctor_checks_the_openai_provider(monkeypatch):
    monkeypatch.setitem(doctor.config.settings, "provider", "openai")
    monkeypatch.setitem(doctor.config.settings, "openai_base_url", "https://openrouter.ai/api/v1")
    monkeypatch.setitem(doctor.config.settings, "openai_model", "")
    assert doctor._provider()[0].status == doctor.FAIL  # no model chosen
    monkeypatch.setitem(doctor.config.settings, "openai_model", "some/model")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    missing = doctor._provider()[0]
    assert missing.status == doctor.FAIL and "OPENAI_API_KEY" in missing.detail
    monkeypatch.setenv("OPENAI_API_KEY", "secret-value")
    found = doctor._provider()[0]
    assert found.status == doctor.OK and "secret-value" not in str(found)  # the key is never printed
    monkeypatch.setitem(doctor.config.settings, "openai_base_url", "http://localhost:11434/v1")
    monkeypatch.delenv("OPENAI_API_KEY")
    assert doctor._provider()[0].status == doctor.OK  # a local model needs no key


def test_doctor_checks_claude_when_it_is_the_provider(monkeypatch):
    monkeypatch.setitem(doctor.config.settings, "provider", "claude")
    monkeypatch.setattr(doctor, "_which", lambda tool: None)
    assert doctor._provider()[0].name == "claude"


def done(out="", code=0):
    return lambda argv, timeout=10: subprocess.CompletedProcess(argv, code, out, "")


def test_ydotool_needs_its_daemon_and_uinput(monkeypatch):
    monkeypatch.setattr(doctor, "_which", lambda tool: "/usr/bin/" + tool)
    monkeypatch.setattr(doctor, "_ydotool_socket", lambda: False)
    monkeypatch.setattr(doctor, "_run", done("inactive"))
    monkeypatch.setattr(doctor.os, "access", lambda path, mode: False)
    by_name = {c.name: c for c in doctor._input()}
    assert by_name["ydotool daemon"].status == doctor.FAIL and "enable --now ydotool" in by_name["ydotool daemon"].fix
    assert by_name["/dev/uinput"].status == doctor.FAIL and "input" in by_name["/dev/uinput"].fix
    monkeypatch.setattr(doctor, "_run", done("active"))
    monkeypatch.setattr(doctor.os, "access", lambda path, mode: True)
    assert all(c.status == doctor.OK for c in doctor._input())


def test_hyprland_checks(monkeypatch):
    monkeypatch.setattr(doctor.compositor, "detect", lambda: "hyprland")
    monkeypatch.setattr(doctor, "_which", lambda tool: None)
    assert doctor._compositor()[0].name == "hyprctl" and doctor._compositor()[0].status == doctor.FAIL
    monkeypatch.setattr(doctor, "_which", lambda tool: "/usr/bin/hyprctl")
    monkeypatch.setattr(doctor, "_run", done('{"tag": "v0.57.2"}'))
    assert "v0.57.2" in doctor._compositor()[0].detail
    monkeypatch.setattr(doctor, "_run", done("not json"))
    assert doctor._compositor()[0].status == doctor.WARN


def test_models_are_warnings_with_a_fix_not_failures(monkeypatch, tmp_path):
    from vexo import wake

    monkeypatch.setattr(wake, "MODEL_FILE", tmp_path / "speaker.onnx")
    monkeypatch.setattr(wake, "VOICE_FILE", tmp_path / "voice.npy")
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))
    checks = {c.name: c for c in doctor._models()}
    assert {c.status for c in checks.values()} == {doctor.WARN}
    assert checks["your voice"].fix == "vexo enroll"
    (tmp_path / "speaker.onnx").write_text("x")
    (tmp_path / "voice.npy").write_text("x")
    (tmp_path / "hf" / "hub" / "models--Systran--faster-whisper-small.en").mkdir(parents=True)
    assert {c.status for c in doctor._models()} == {doctor.OK}


def test_system_checks_never_fail_on_a_laptop_without_a_gpu(monkeypatch):
    monkeypatch.setattr(doctor, "_which", lambda tool: None)
    checks = {c.name: c for c in doctor._system()}
    assert checks["gpu"].status == doctor.OK and "CPU" in checks["gpu"].detail
    assert checks["service"].status == doctor.OK and "not running" in checks["service"].detail


def test_low_disk_space_is_a_warning(monkeypatch):
    monkeypatch.setattr(doctor, "_which", lambda tool: None)
    monkeypatch.setattr(doctor.shutil, "disk_usage", lambda path: type("U", (), {"free": 1_000_000_000})())
    assert {c.name: c for c in doctor._system()}["disk space"].status == doctor.WARN


def test_overlay_and_config_messages(monkeypatch):
    from vexo import status

    monkeypatch.setattr(status, "overlay_installed", lambda: False)
    missing = doctor._overlay()[0]
    assert missing.status == doctor.WARN and "install-overlay" in missing.fix
    monkeypatch.setattr(doctor.config, "problems", ["unknown setting 'wak'"])
    assert doctor._config()[0].status == doctor.WARN and "wak" in doctor._config()[0].detail


def test_doctor_reports_the_detected_compositor_and_its_version(monkeypatch):
    monkeypatch.setattr(doctor.compositor, "detect", lambda: "sway")
    monkeypatch.setattr(doctor, "_which", lambda tool: "/usr/bin/swaymsg")
    monkeypatch.setattr(doctor, "_run", done('{"human_readable": "1.10"}'))
    [check] = doctor._compositor()
    assert check.status == doctor.OK and "sway" in check.detail and "1.10" in check.detail


def test_doctor_without_a_supported_compositor_warns_and_does_not_fail(monkeypatch):
    monkeypatch.setattr(doctor.compositor, "detect", lambda: None)
    [check] = doctor._compositor()
    assert check.status == doctor.WARN and "window" in check.detail


def test_doctor_a_compositor_that_will_not_answer_is_a_warning(monkeypatch):
    monkeypatch.setattr(doctor.compositor, "detect", lambda: "hyprland")
    monkeypatch.setattr(doctor, "_which", lambda tool: "/usr/bin/hyprctl")

    def broken(argv, timeout=10):
        raise OSError("gone")

    monkeypatch.setattr(doctor, "_run", broken)
    [check] = doctor._compositor()
    assert check.status == doctor.WARN


def test_brightness_tool_is_optional(monkeypatch):
    monkeypatch.setattr(doctor, "_which", lambda tool: None if tool == "brightnessctl" else f"/usr/bin/{tool}")
    monkeypatch.setattr(doctor, "_run", done("active"))
    monkeypatch.setattr(doctor, "_provider", lambda: [])
    checks = {c.name: c for c in doctor.check_all()}
    assert checks["brightnessctl"].status == doctor.WARN


def test_xdg_open_is_optional(monkeypatch):
    monkeypatch.setattr(doctor, "_which", lambda tool: None if tool == "xdg-open" else f"/usr/bin/{tool}")
    monkeypatch.setattr(doctor, "_run", done("active"))
    monkeypatch.setattr(doctor, "_provider", lambda: [])
    checks = {c.name: c for c in doctor.check_all()}
    assert checks["xdg-open"].status == doctor.WARN


def test_ydotool_daemon_started_without_systemd_counts_as_running(monkeypatch):
    monkeypatch.setattr(doctor, "_which", lambda tool: None if tool == "systemctl" else "/usr/bin/" + tool)
    monkeypatch.setattr(doctor, "_ydotool_socket", lambda: True)
    monkeypatch.setattr(doctor.os, "access", lambda path, mode: True)
    assert all(c.status == doctor.OK for c in doctor._input() if c.name != "ydotool")


def test_ydotool_socket_is_found_where_ydotoold_puts_it(monkeypatch, tmp_path):
    import socket

    monkeypatch.delenv("YDOTOOL_SOCKET", raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    assert doctor._ydotool_socket() is False
    sock = socket.socket(socket.AF_UNIX)
    sock.bind(str(tmp_path / ".ydotool_socket"))
    try:
        assert doctor._ydotool_socket() is True
    finally:
        sock.close()
    (tmp_path / ".ydotool_socket").unlink()
    (tmp_path / "custom.sock").write_text("a plain file is not a socket")
    monkeypatch.setenv("YDOTOOL_SOCKET", str(tmp_path / "custom.sock"))
    assert doctor._ydotool_socket() is False


def test_a_socket_owned_by_someone_else_is_not_ydotoold(monkeypatch, tmp_path):
    import socket

    monkeypatch.delenv("YDOTOOL_SOCKET", raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    sock = socket.socket(socket.AF_UNIX)
    sock.bind(str(tmp_path / ".ydotool_socket"))
    try:
        other_user = os.getuid() + 1
        monkeypatch.setattr(doctor.os, "getuid", lambda: other_user)  # so the socket is not ours
        assert doctor._ydotool_socket() is False
    finally:
        sock.close()


def test_a_terminal_gets_colour_but_a_pipe_or_no_color_does_not(capsys, monkeypatch):
    checks = [doctor.Check("a", doctor.OK, "fine"), doctor.Check("b", doctor.WARN, "hmm", "do this")]
    doctor.report(checks)
    assert "\033[" not in capsys.readouterr().out  # captured output is not a terminal
    monkeypatch.setattr(doctor.sys.stdout, "isatty", lambda: True, raising=False)
    monkeypatch.delenv("NO_COLOR", raising=False)
    doctor.report(checks)
    assert "\033[32m  ok  \033[0m" in capsys.readouterr().out
    monkeypatch.setenv("NO_COLOR", "1")
    doctor.report(checks)
    assert "\033[" not in capsys.readouterr().out

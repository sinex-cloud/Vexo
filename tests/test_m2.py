"""M2: config validation, friendly errors, the doctor, and the checked model download."""

import json
import subprocess
import sys

import numpy as np
import pytest

from vexo import audio, config, desktop, doctor, errors, log, wake

# ---- config -----------------------------------------------------------------

def test_good_config_changes_only_what_it_names():
    s, problems = config.check({"hold": 0.5, "claude_model": "haiku"})
    assert problems == [] and s["hold"] == 0.5 and s["claude_model"] == "haiku" and s["window"] == 20.0


def test_unknown_key_suggests_the_close_one():
    s, problems = config.check({"holld": 1})
    assert len(problems) == 1 and "hold" in problems[0]


@pytest.mark.parametrize("bad", [{"hold": "fast"}, {"hold": -1}, {"speaker_threshold": 5},
                                 {"speech_device": "tpu"}, {"popups": "yes"}, {"window": True}])
def test_bad_value_warns_and_keeps_the_default(bad):
    key = next(iter(bad))
    s, problems = config.check(bad)
    assert problems and s[key] == config._DEFAULTS[key]


def test_int_is_accepted_for_a_float_setting():
    s, problems = config.check({"window": 30})
    assert problems == [] and s["window"] == 30.0 and isinstance(s["window"], float)


def test_missing_file_means_defaults(tmp_path):
    s, problems = config.load(tmp_path / "nope.toml")
    assert problems == [] and s == config._DEFAULTS


def test_broken_toml_never_raises(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("hold = [unclosed")
    s, problems = config.load(path)
    assert s == config._DEFAULTS and "cannot read" in problems[0]


def test_data_dir_follows_xdg(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert config._xdg("XDG_DATA_HOME", ".local/share") == tmp_path


# ---- errors and logging -----------------------------------------------------

def test_missing_tool_message_names_the_package():
    e = errors.ToolMissing("grim")
    assert "sudo pacman -S grim" in str(e) and "vexo doctor" in str(e) and isinstance(e, FileNotFoundError)


def test_missing_claude_gives_no_pacman_line():
    assert "pacman" not in str(errors.ToolMissing("claude"))


def test_desktop_run_turns_a_missing_tool_into_toolmissing(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError(2, "no such file")
    monkeypatch.setattr(desktop.subprocess, "run", boom)
    with pytest.raises(errors.ToolMissing):
        desktop._run(["grim", "-"])


def test_missing_pw_record_is_friendly(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError(2, "no such file")
    monkeypatch.setattr(audio.subprocess, "Popen", boom)
    with pytest.raises(errors.ToolMissing):
        next(audio.frames())


def test_log_writes_to_the_current_stderr(capsys):
    log.log.info("hello")
    assert capsys.readouterr().err == "vexo: hello\n"


def test_debug_is_off_by_default_and_toggles():
    assert not log.debug_on()
    log.set_debug(True)
    try:
        assert log.debug_on()
    finally:
        log.set_debug(False)
    assert not log.debug_on()


# ---- the doctor -------------------------------------------------------------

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


def test_doctor_hyprland_outside_a_session_fails(monkeypatch):
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
    assert doctor._hyprland()[0].status == doctor.FAIL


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


# ---- the checked model download ----------------------------------------------

def test_download_rejects_a_file_with_the_wrong_checksum(monkeypatch, tmp_path):
    monkeypatch.setattr(wake, "MODEL_FILE", tmp_path / "speaker.onnx")
    monkeypatch.setattr(wake, "DATA_DIR", tmp_path)
    monkeypatch.setattr(wake.urllib.request, "urlretrieve", lambda url, dest: open(dest, "wb").write(b"not the model"))
    with pytest.raises(RuntimeError, match="checksum"):
        wake._download_model()
    assert not wake.MODEL_FILE.exists() and not list(tmp_path.glob("*.part"))


def test_download_keeps_a_file_with_the_right_checksum(monkeypatch, tmp_path):
    monkeypatch.setattr(wake, "MODEL_FILE", tmp_path / "speaker.onnx")
    monkeypatch.setattr(wake, "DATA_DIR", tmp_path)
    monkeypatch.setattr(wake, "MODEL_SHA256", wake.hashlib.sha256(b"model").hexdigest())
    monkeypatch.setattr(wake.urllib.request, "urlretrieve", lambda url, dest: open(dest, "wb").write(b"model"))
    wake._download_model()
    assert wake.MODEL_FILE.read_bytes() == b"model"


def test_download_network_failure_is_a_clear_error(monkeypatch, tmp_path):
    monkeypatch.setattr(wake, "MODEL_FILE", tmp_path / "speaker.onnx")
    monkeypatch.setattr(wake, "DATA_DIR", tmp_path)

    def offline(url, dest):
        raise OSError("network is unreachable")
    monkeypatch.setattr(wake.urllib.request, "urlretrieve", offline)
    with pytest.raises(RuntimeError, match="could not download"):
        wake._download_model()


def test_the_pinned_checksum_matches_the_model_in_use():
    from pathlib import Path
    real = Path.home() / ".local/share/vexo/speaker.onnx"
    if not real.exists():
        pytest.skip("speaker model not downloaded on this machine")
    assert wake._sha256(real) == wake.MODEL_SHA256


# ---- microphone reconnect -----------------------------------------------------

def test_lost_microphone_is_reopened_a_few_times_then_gives_up(monkeypatch, capsys):
    from vexo import runner

    slept = []
    monkeypatch.setattr(runner.time, "sleep", slept.append)
    monkeypatch.setattr(audio, "frames", lambda: iter([np.zeros(1280, np.int16)]))

    class Quiet:
        def mode(self):
            return "sleeping"

    assert list(runner.reopen_mic(1, Quiet()))  # a working new stream
    assert slept == [runner.MIC_RETRY_WAIT]
    assert "reopening (1/3)" in capsys.readouterr().err
    with pytest.raises(SystemExit, match="could not be reopened"):
        runner.reopen_mic(runner.MIC_RETRIES + 1, Quiet())


def test_cli_doctor_and_config_commands_run(monkeypatch, capsys):
    from vexo import cli

    monkeypatch.setattr(doctor, "check_all", lambda: [doctor.Check("x", doctor.OK, "fine")])
    with pytest.raises(SystemExit) as e:
        cli.main(["doctor"])
    assert e.value.code == 0
    cli.main(["config"])
    out = capsys.readouterr().out
    assert "hold = " in out and "file:" in out


def test_run_prints_a_missing_tool_as_one_line_not_a_traceback(monkeypatch):
    from vexo import cli, runner

    def boom(record):
        raise errors.ToolMissing("grim")
    monkeypatch.setattr(runner, "run", boom)
    with pytest.raises(SystemExit) as e:
        cli.main(["run"])
    assert "grim is not installed" in str(e.value)


# ---- M3: popups without the overlay, and the login service ----------------------------

def test_without_the_overlay_replies_are_popups(tmp_path, monkeypatch):
    from vexo import runner, status
    from vexo.config import settings

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    popups = []
    monkeypatch.setattr(runner.desktop, "notify", popups.append)
    monkeypatch.setitem(settings, "popups", False)
    monkeypatch.setattr(status, "overlay_installed", lambda: False)
    runner.announce("Done")
    assert popups == ["Done"]
    status.clear()


def test_overlay_is_found_by_its_plugin_folder(tmp_path, monkeypatch):
    from vexo import status

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert not status.overlay_installed()
    (tmp_path / "omarchy" / "plugins" / "someone.vexo-overlay").mkdir(parents=True)
    assert status.overlay_installed()


@pytest.fixture
def systemd(tmp_path, monkeypatch):
    from vexo import service

    monkeypatch.setattr(service, "CONFIG_FILE", tmp_path / "vexo" / "config.toml")
    calls = []
    monkeypatch.setattr(service, "_systemctl", lambda *a: calls.append(a))
    return service, calls


def test_install_writes_a_unit_that_runs_this_python(systemd):
    service, calls = systemd
    service.install()
    text = service.unit_path().read_text()
    assert f'ExecStart="{sys.executable}" -m vexo run' in text and text.startswith(service.MARK)
    assert "/home/" not in text.replace(sys.executable, "")  # no folder of the author's is baked in
    assert calls == [("daemon-reload",)]


def test_install_now_enables_and_starts(systemd):
    service, calls = systemd
    service.install(now=True)
    assert ("enable", "--now", "vexo.service") in calls


def test_install_never_replaces_a_file_it_did_not_write(systemd, tmp_path):
    service, _ = systemd
    service.unit_path().parent.mkdir(parents=True)
    other = tmp_path / "mine.service"
    other.write_text("[Unit]\n")
    service.unit_path().symlink_to(other)  # like a dev setup that links to its repo's unit
    with pytest.raises(RuntimeError, match="not written by Vexo"):
        service.install()
    assert service.unit_path().is_symlink() and other.read_text() == "[Unit]\n"
    service.install(force=True)  # replaces the link, never writes through it
    assert not service.unit_path().is_symlink() and other.read_text() == "[Unit]\n"


def test_install_twice_is_fine(systemd):
    service, _ = systemd
    service.install()
    service.install()


def test_uninstall_removes_only_its_own_unit(systemd):
    service, calls = systemd
    assert "no Vexo service" in service.uninstall()
    service.install()
    assert "removed" in service.uninstall() and not service.unit_path().exists()
    service.unit_path().write_text("[Unit]\n")
    with pytest.raises(RuntimeError, match="left alone"):
        service.uninstall()
    assert service.unit_path().exists()


def test_uninstall_survives_systemd_not_running(systemd, monkeypatch):
    service, _ = systemd
    service.install()

    def broken(*a):
        if a[0] == "disable":
            raise subprocess.CalledProcessError(1, "systemctl")
    monkeypatch.setattr(service, "_systemctl", broken)
    assert "removed" in service.uninstall()

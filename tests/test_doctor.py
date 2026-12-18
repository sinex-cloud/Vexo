"""`vexo doctor`: what it checks and how it reports."""

import json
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

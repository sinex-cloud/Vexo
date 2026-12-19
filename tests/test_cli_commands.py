"""Each `vexo` subcommand reaches the code it names, and the small commands print what they should."""

import os

import numpy as np
import pytest

from vexo import audio, cli, fastlane, miccheck, models, service, speech, wake, wizard


def test_say_runs_a_fast_command_and_says_so(monkeypatch, capsys):
    monkeypatch.setattr(fastlane, "execute", lambda action: True)
    cli.main(["say", "workspace", "two"])
    assert capsys.readouterr().out.strip() == "done: workspace 2"


@pytest.mark.parametrize("text", ["write me a poem", "stop"])
def test_say_refuses_what_is_not_a_plain_fast_command(text, monkeypatch, capsys):
    monkeypatch.setattr(fastlane, "execute", lambda action: pytest.fail("must not run"))
    cli.cmd_say(text)
    assert "not a fast command" in capsys.readouterr().out


def test_once_hears_a_sentence_then_runs_it(monkeypatch, capsys):
    monkeypatch.setattr(speech, "load", lambda: None)
    monkeypatch.setattr(audio, "speech_detector", lambda: None)
    closed = []
    monkeypatch.setattr(audio, "frames", lambda: type("M", (), {"close": lambda self: closed.append(1)})())
    monkeypatch.setattr(audio, "record_utterance", lambda *a, **k: np.zeros(16000, np.int16))
    monkeypatch.setattr(speech, "transcribe", lambda pcm: "scroll down")
    ran = []
    monkeypatch.setattr(fastlane, "execute", lambda action: ran.append(action.name) or True)
    cli.main(["once"])
    out = capsys.readouterr().out
    assert "heard 'scroll down'" in out and "done: scroll" in out and ran == ["scroll"] and closed == [1]


def test_once_says_so_when_nothing_is_heard(monkeypatch, capsys):
    monkeypatch.setattr(speech, "load", lambda: None)
    monkeypatch.setattr(audio, "speech_detector", lambda: None)
    monkeypatch.setattr(audio, "frames", lambda: type("M", (), {"close": lambda self: None})())
    monkeypatch.setattr(audio, "record_utterance", lambda *a, **k: None)
    cli.cmd_listen_once()
    assert "Heard nothing." in capsys.readouterr().out


class _Mic:
    """An endless microphone of loud-ish frames."""

    def __iter__(self):
        return self

    def __next__(self):
        return np.full(audio.FRAME, 3000, np.int16)

    def close(self):
        pass


def test_mic_reports_the_level(monkeypatch, capsys):
    monkeypatch.setattr(audio, "frames", _Mic)
    monkeypatch.setattr(audio, "mic_verdict", lambda pcm: f"verdict for {len(pcm)} samples")
    cli.main(["mic"])
    five_seconds = int(5 * audio.RATE / audio.FRAME) * audio.FRAME  # whole frames
    assert f"verdict for {five_seconds} samples" in capsys.readouterr().out


def test_enroll_command_runs_the_enrollment(monkeypatch):
    seen = []
    monkeypatch.setattr(wake, "enroll", lambda: seen.append("enrolled"))
    cli.main(["enroll"])
    assert seen == ["enrolled"]


def test_setup_command_passes_the_real_steps_to_the_wizard(monkeypatch):
    got = {}
    monkeypatch.setattr(wizard, "run", lambda **kw: got.update(kw) or 0)
    with pytest.raises(SystemExit) as e:
        cli.main(["setup"])
    assert e.value.code == 0
    assert got["enroll"] is wake.enroll and got["mic"] is cli.cmd_mic
    monkeypatch.setattr(service, "install", lambda now=False, force=False: f"installed now={now}")
    assert got["install"]() == "installed now=True"


def test_service_commands_report_errors_without_a_traceback(monkeypatch):
    def refuse(now=False, force=False):
        raise RuntimeError("already exists")

    monkeypatch.setattr(service, "install", refuse)
    with pytest.raises(SystemExit, match="already exists"):
        cli.main(["install-service"])


def test_uninstall_service_prints_what_it_did(monkeypatch, capsys):
    monkeypatch.setattr(service, "uninstall", lambda: "removed it")
    cli.main(["uninstall-service"])
    assert capsys.readouterr().out.strip() == "removed it"


def test_download_models_with_yes_does_not_ask(monkeypatch, capsys):
    monkeypatch.setattr(models, "missing", lambda: ["speech"])
    asked = []
    monkeypatch.setattr(models, "ensure", lambda ask, say, interactive: asked.append(ask("download?")) or True)
    cli.main(["download-models", "--yes"])
    assert asked == ["y"] and "Done." in capsys.readouterr().out


def test_download_models_says_when_nothing_is_missing(monkeypatch, capsys):
    monkeypatch.setattr(models, "missing", lambda: [])
    cli.cmd_download_models(False)
    assert "already downloaded" in capsys.readouterr().out


def test_download_models_declined_exits_with_a_message(monkeypatch):
    monkeypatch.setattr(models, "missing", lambda: ["speech"])
    monkeypatch.setattr(models, "ensure", lambda ask, say, interactive: False)
    with pytest.raises(SystemExit, match="not downloaded"):
        cli.cmd_download_models(False)


def test_run_turns_ctrl_c_into_a_quiet_exit(monkeypatch, capsys):
    def interrupted(record=False):
        raise KeyboardInterrupt

    monkeypatch.setattr(runner_module(), "run", interrupted)
    cli.main(["run"])  # no traceback


def test_run_names_the_missing_tool(monkeypatch):
    def missing(record=False):
        raise FileNotFoundError("grim is not installed")

    monkeypatch.setattr(runner_module(), "run", missing)
    with pytest.raises(SystemExit, match="grim is not installed"):
        cli.main(["run"])


def runner_module():
    from vexo import runner

    return runner


def test_say_dry_run_shows_what_would_happen_and_does_nothing(monkeypatch, capsys):
    monkeypatch.setattr(fastlane, "execute", lambda action: pytest.fail("a dry run must not run anything"))
    cli.main(["say", "--dry-run", "workspace", "two"])
    assert capsys.readouterr().out.strip() == "would run: workspace 2"


def test_say_dry_run_of_something_for_the_ai_says_so(monkeypatch, capsys):
    monkeypatch.setattr(fastlane, "execute", lambda action: pytest.fail("a dry run must not run anything"))
    cli.main(["say", "--dry-run", "write", "me", "a", "poem"])
    assert "not a fast command" in capsys.readouterr().out


def test_say_dry_run_of_your_own_command_shows_the_program(monkeypatch, capsys):
    monkeypatch.setattr(fastlane, "_CUSTOM", {"lock the screen": ["loginctl", "lock-session"]})
    monkeypatch.setattr(fastlane, "execute", lambda action: pytest.fail("a dry run must not run anything"))
    cli.main(["say", "--dry-run", "lock", "the", "screen"])
    assert capsys.readouterr().out.strip() == "would run: custom lock the screen (loginctl lock-session)"


def test_status_says_when_vexo_is_not_running(capsys):
    with pytest.raises(SystemExit) as e:
        cli.cmd_status()
    assert "not running" in str(e.value)


def test_status_shows_the_mode_and_what_it_last_said(capsys):
    from vexo import status

    status.pid_file().parent.mkdir(parents=True, exist_ok=True)
    status.pid_file().write_text(str(os.getpid()))  # a process that is certainly alive
    status.write("listening", left=12)
    status.say("Opened Files.", 5)
    cli.cmd_status()
    out = capsys.readouterr().out
    assert "running" in out and "listening" in out and "Opened Files." in out and "provider" in out


def test_say_prints_the_answer_of_a_command_that_answers(capsys, monkeypatch):
    monkeypatch.setattr(fastlane, "execute", lambda action: "Battery 57%, discharging.")
    cli.cmd_say("battery level")
    assert capsys.readouterr().out.strip() == "Battery 57%, discharging."


def test_say_dry_run_of_a_chain_lists_each_step(monkeypatch, capsys):
    monkeypatch.setattr(fastlane, "execute", lambda action: pytest.fail("a dry run must not run anything"))
    cli.main(["say", "--dry-run", "workspace", "2", "and", "then", "fullscreen"])
    assert capsys.readouterr().out.splitlines() == ["would run: workspace 2", "would run: fullscreen"]


def test_say_runs_a_chain_in_order_and_stops_at_the_first_failure(monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(fastlane, "execute", lambda action: ran.append(action.name) or action.name != "workspace")
    cli.main(["say", "fullscreen", "and", "workspace", "2", "and", "reload"])
    assert ran == ["fullscreen", "workspace"]
    assert capsys.readouterr().out.splitlines() == ["done: fullscreen", "stopped: workspace 2 did not work"]


def test_mic_check_offers_to_teach_a_misheard_wake_phrase(monkeypatch, capsys):
    import sys

    attempts = [miccheck.Attempt("so snack", False, 0.5, 0.35, -20, False)]
    monkeypatch.setattr(speech, "load", lambda: None)
    monkeypatch.setattr(wake, "embed", lambda pcm: None)
    monkeypatch.setattr(wake, "from_the_microphone", lambda: None)
    monkeypatch.setattr(miccheck, "run", lambda record, transcribe: attempts)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    cli.cmd_mic_check()
    assert "Remembered" in capsys.readouterr().out
    assert wake.strip_wake("so snack open the browser") == "open the browser"


def test_mic_check_teaches_nothing_without_a_yes(monkeypatch):
    import sys

    attempts = [miccheck.Attempt("so snack", False, 0.5, 0.35, -20, False)]
    monkeypatch.setattr(speech, "load", lambda: None)
    monkeypatch.setattr(wake, "embed", lambda pcm: None)
    monkeypatch.setattr(wake, "from_the_microphone", lambda: None)
    monkeypatch.setattr(miccheck, "run", lambda record, transcribe: attempts)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: "")
    cli.cmd_mic_check()
    assert wake.spellings() == []

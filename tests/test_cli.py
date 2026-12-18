"""The `vexo` command line."""

import os
import signal

import pytest

from vexo import cli, doctor, errors, runner, status


def test_run_records_only_when_asked(monkeypatch):
    seen = []
    monkeypatch.setattr(runner, "run", lambda record=False: seen.append(record))
    cli.main(["run"])
    cli.main(["run", "--record"])
    assert seen == [False, True]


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


def test_vexo_stop_signals_the_running_process(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    (tmp_path / "vexo").mkdir()
    status.pid_file().write_text(str(os.getpid()))
    got = []
    signal.signal(signal.SIGUSR1, lambda *_: got.append(1))
    cli.cmd_stop()
    assert got == [1]


def test_vexo_stop_says_so_when_it_is_not_running(tmp_path, monkeypatch):
    import pytest

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    with pytest.raises(SystemExit):
        cli.cmd_stop()


def test_version_flag_prints_the_package_version(capsys):
    import pytest

    with pytest.raises(SystemExit) as e:
        cli.main(["--version"])
    assert e.value.code == 0 and capsys.readouterr().out.startswith("vexo ")


def test_routines_lists_and_forgets(tmp_path, monkeypatch, capsys):
    from vexo.learn import store

    monkeypatch.setattr(store, "ROUTINES_FILE", tmp_path / "r.json")
    cli.cmd_routines(None)
    assert "No routines yet" in capsys.readouterr().out
    store.Routines().add("work mode", [], [{"tool": "fullscreen", "args": {}}])
    cli.cmd_routines(None)
    assert "work mode: 1 steps (fullscreen)" in capsys.readouterr().out
    with pytest.raises(SystemExit) as exc:
        cli.cmd_routines("work mode")
    assert exc.value.code == 0
    with pytest.raises(SystemExit, match="no routine called"):
        cli.cmd_routines("work mode")


def test_vexo_wake_signals_the_running_process(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    (tmp_path / "vexo").mkdir()
    status.pid_file().write_text(str(os.getpid()))
    got = []
    signal.signal(signal.SIGUSR2, lambda *_: got.append(1))
    cli.cmd_wake()
    assert got == [1]
    status.pid_file().unlink()
    with pytest.raises(SystemExit):
        cli.cmd_wake()

"""The systemd user service installer."""

import subprocess
import sys

import pytest

from vexo import service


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


def test_the_unit_cannot_gain_new_privileges():
    assert "NoNewPrivileges=yes" in service.unit_text()


def test_a_python_path_with_systemd_special_characters_is_escaped(monkeypatch):
    """systemd expands % and $ even inside quotes, so a path such as /home/a%h/py would run something else."""
    monkeypatch.setattr(service.sys, "executable", "/home/a%h/$HOME/py")
    line = next(x for x in service.unit_text().splitlines() if x.startswith("ExecStart="))
    assert line == 'ExecStart="/home/a%%h/$$HOME/py" -m vexo run'

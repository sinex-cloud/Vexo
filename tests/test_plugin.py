"""`vexo install-overlay`: copying the plugin, never overwriting what is not ours."""

import json

import pytest

from vexo import plugin


@pytest.fixture
def omarchy(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    (tmp_path / "omarchy").mkdir()
    return tmp_path / "omarchy" / "plugins" / plugin.PLUGIN_ID


def test_the_plugin_ships_with_the_package():
    manifest = json.loads((plugin.SOURCE / "manifest.json").read_text())
    assert manifest["id"] == plugin.PLUGIN_ID and (plugin.SOURCE / "Vexo.qml").exists()


def test_install_copies_and_says_what_to_run_next(omarchy):
    message = plugin.install()
    assert (omarchy / "Vexo.qml").exists() and not omarchy.is_symlink()
    assert "omarchy plugin enable sinex-cloud.vexo-overlay" in message and "omarchy-restart-shell" in message


def test_install_now_runs_the_omarchy_commands_in_order(omarchy):
    ran = []
    plugin.install(now=True, run=lambda cmd, **kw: ran.append(cmd))
    assert ran == plugin.AFTER


def test_installing_again_updates_our_own_copy(omarchy):
    plugin.install()
    (omarchy / "Vexo.qml").write_text("old")
    plugin.install()
    assert (omarchy / "Vexo.qml").read_text() != "old"


def test_a_folder_that_is_not_ours_is_not_replaced_without_force(omarchy):
    omarchy.mkdir(parents=True)
    (omarchy / "mine.txt").write_text("keep")
    with pytest.raises(RuntimeError, match="--force"):
        plugin.install()
    assert (omarchy / "mine.txt").exists()
    plugin.install(force=True)
    assert not (omarchy / "mine.txt").exists() and (omarchy / "Vexo.qml").exists()


def test_a_symlinked_dev_install_is_not_touched_without_force(omarchy, tmp_path):
    omarchy.parent.mkdir(parents=True)
    omarchy.symlink_to(plugin.SOURCE)
    with pytest.raises(RuntimeError, match="--force"):
        plugin.install()
    assert omarchy.is_symlink()


def test_without_omarchy_it_says_so(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    with pytest.raises(RuntimeError, match="Omarchy was not found"):
        plugin.install()


def test_uninstall_removes_only_our_copy(omarchy):
    assert "No overlay" in plugin.uninstall()
    plugin.install()
    assert "Removed" in plugin.uninstall() and not omarchy.exists()

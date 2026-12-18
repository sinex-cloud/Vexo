"""Settings: defaults, validation and the config file."""

import pytest

from vexo import config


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


def test_private_dir_is_made_for_you_alone(tmp_path):
    folder = config.private_dir(tmp_path / "a" / "vexo")
    assert folder.is_dir() and (folder.stat().st_mode & 0o777) == 0o700


def test_private_dir_tightens_a_folder_that_was_open_to_others(tmp_path):
    folder = tmp_path / "vexo"
    folder.mkdir(mode=0o755)
    folder.chmod(0o755)
    config.private_dir(folder)
    assert (folder.stat().st_mode & 0o777) == 0o700


def test_private_dir_can_also_close_the_files_an_older_version_left_open(tmp_path):
    folder = tmp_path / "vexo"
    folder.mkdir()
    (folder / "voice.npy").write_bytes(b"x")
    (folder / "voice.npy").chmod(0o644)
    (folder / "recordings").mkdir()
    (folder / "recordings").chmod(0o755)
    config.private_dir(folder, tighten_files=True)
    assert ((folder / "voice.npy").stat().st_mode & 0o777) == 0o600
    assert ((folder / "recordings").stat().st_mode & 0o777) == 0o755  # a folder inside is left to its own rules
    config.private_dir(folder)
    assert ((folder / "voice.npy").stat().st_mode & 0o777) == 0o600

"""Every test gets its own runtime directory, so none of them touches the real state or approval files."""

import pytest


@pytest.fixture(autouse=True)
def runtime_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))


@pytest.fixture(autouse=True)
def no_real_window(monkeypatch):
    """Tests never ask the real compositor which window is focused."""
    from vexo import desktop

    monkeypatch.setattr(desktop, "active_address", lambda: "")


@pytest.fixture(autouse=True)
def hyprland_session(monkeypatch):
    """Tests run as if on Hyprland, whatever the machine is; the compositor tests choose their own."""
    from vexo import compositor
    from vexo.compositor import hyprland

    monkeypatch.setattr(compositor, "_chosen", hyprland)


@pytest.fixture(autouse=True)
def no_custom_commands(monkeypatch):
    """Whatever is in the developer's own commands.toml, tests start with none."""
    from vexo import fastlane

    monkeypatch.setattr(fastlane, "_CUSTOM", {})


@pytest.fixture(autouse=True)
def fixed_apps(monkeypatch):
    """Whichever apps are installed on the developer's machine, tests know the same few."""
    from vexo import desktop

    monkeypatch.setattr(desktop, "knows_app", lambda name: name.lower() in {"terminal", "files", "browser", "spotify", "firefox"})


@pytest.fixture(autouse=True)
def no_learned_spellings(tmp_path, monkeypatch):
    """Whatever spellings the developer taught their own wake phrase, tests start with none, in a private file."""
    from vexo import wake

    monkeypatch.setattr(wake, "SPELLINGS_FILE", tmp_path / "data" / "wake_spellings.json")
    monkeypatch.setattr(wake, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(wake, "_spellings", None)

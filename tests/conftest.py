"""Every test gets its own runtime directory, so none of them touches the real state or approval files."""

import pytest


@pytest.fixture(autouse=True)
def runtime_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))

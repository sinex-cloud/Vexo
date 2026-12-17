from pathlib import Path

from vexo.apps import App, list_apps, match_app


def write_desktop(d: Path, filename: str, name: str, extra: str = "") -> None:
    (d / filename).write_text(f"[Desktop Entry]\nType=Application\nName={name}\nExec=x\n{extra}")


APPS = [App("Firefox", "firefox.desktop"), App("Kitty", "kitty.desktop")]


def test_list_apps_reads_name_and_id(tmp_path):
    write_desktop(tmp_path, "firefox.desktop", "Firefox")
    assert list_apps([tmp_path]) == [App("Firefox", "firefox.desktop")]


def test_list_apps_skips_hidden(tmp_path):
    write_desktop(tmp_path, "a.desktop", "A", "NoDisplay=true\n")
    write_desktop(tmp_path, "b.desktop", "B", "Hidden=true\n")
    write_desktop(tmp_path, "c.desktop", "C")
    assert [a.name for a in list_apps([tmp_path])] == ["C"]


def test_match_exact_ignores_case():
    assert match_app("FIREFOX", APPS) == APPS[0]


def test_match_close_spelling():
    assert match_app("fire fox", APPS) == APPS[0]


def test_match_unknown_returns_none():
    assert match_app("photoshop", APPS) is None


def test_match_prefers_exact_over_partial():
    apps = [App("Code - OSS", "oss.desktop"), App("Code", "code.desktop")]
    assert match_app("code", apps) == apps[1]

"""Finding apps by name."""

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


def test_a_short_name_is_not_guessed_when_several_apps_have_it():
    from vexo.apps import match_app

    apps = [App("Visual Studio Code", "vscode.desktop"), App("Claude Code", "claude.desktop"),
            App("Codex", "codex.desktop"), App("LibreOffice Writer", "writer.desktop")]
    assert match_app("code", apps, cutoff=0.8) is None  # was Codex
    assert match_app("codex", apps, cutoff=0.8).name == "Codex"
    assert match_app("studio", apps, cutoff=0.8).name == "Visual Studio Code"
    assert match_app("writer", apps, cutoff=0.8).name == "LibreOffice Writer"


def test_list_apps_reads_the_generic_name(tmp_path):
    write_desktop(tmp_path, "cliamp.desktop", "cliamp", "GenericName=Music Player\n")
    [app] = list_apps([tmp_path])
    assert app.aliases == ("music player",)


def test_an_app_is_found_by_the_kind_of_app_it_says_it_is():
    apps = [App("cliamp", "cliamp.desktop", ("music player",)), App("Pinta", "pinta.desktop", ("image editor",))]
    assert match_app("music player", apps, cutoff=0.8).name == "cliamp"
    assert match_app("Image Editor", apps, cutoff=0.8).name == "Pinta"


def test_a_kind_shared_by_several_apps_is_not_guessed():
    apps = [App("Visual Studio Code", "code.desktop", ("text editor",)), App("Neovim", "nvim.desktop", ("text editor",))]
    assert match_app("text editor", apps, cutoff=0.8) is None  # the AI can ask which


def test_a_name_wins_over_a_kind():
    apps = [App("Text Editor", "gedit.desktop"), App("Neovim", "nvim.desktop", ("text editor",))]
    assert match_app("text editor", apps, cutoff=0.8).name == "Text Editor"

"""Your own voice commands from ~/.config/vexo/commands.toml: a phrase and the program it runs. No shell is ever used."""

import pytest

from vexo import commands


def write(tmp_path, text):
    path = tmp_path / "commands.toml"
    path.write_text(text)
    return path


def test_a_missing_file_is_just_no_commands(tmp_path):
    assert commands.load(tmp_path / "nope.toml") == ({}, [])


def test_phrases_are_normalized_and_text_commands_are_split_like_a_shell_would_without_running_one(tmp_path):
    path = write(tmp_path, '''[commands]
"Lock the screen!" = "loginctl lock-session"
"night   light" = ["hyprctl", "dispatch", "exec", "hyprsunset"]
"say hi" = "notify-send 'Hello there' body"
''')
    found, problems = commands.load(path)
    assert problems == []
    assert found == {
        "lock the screen": ["loginctl", "lock-session"],
        "night light": ["hyprctl", "dispatch", "exec", "hyprsunset"],
        "say hi": ["notify-send", "Hello there", "body"],
    }


@pytest.mark.parametrize("body,fragment", [
    ('"a" = 5', "must be text or a list"),
    ('"a" = ""', "empty"),
    ('"a" = []', "empty"),
    ('"a" = ["ls", 3]', "must be text or a list of text"),
    ('"a" = "echo \'unclosed"', "quote"),
    ('"" = "ls"', "empty phrase"),
    ('"' + "word " * 20 + '" = "ls"', "too long"),
])
def test_a_bad_entry_is_skipped_with_a_plain_sentence(tmp_path, body, fragment):
    found, problems = commands.load(write(tmp_path, f"[commands]\n{body}\n"))
    assert found == {} and len(problems) == 1 and fragment in problems[0]


def test_the_good_entries_survive_a_bad_one(tmp_path):
    found, problems = commands.load(write(tmp_path, '[commands]\n"good" = "ls"\n"bad" = 5\n'))
    assert list(found) == ["good"] and len(problems) == 1


def test_a_broken_file_is_one_problem_not_a_crash(tmp_path):
    found, problems = commands.load(write(tmp_path, "[commands\nnot toml"))
    assert found == {} and len(problems) == 1 and "commands.toml" in problems[0]


def test_phrases_that_mean_stop_cannot_be_taken_over(tmp_path):
    path = write(tmp_path, '[commands]\n"stop" = "ls"\n"sleep" = "ls"\n"fine" = "ls"\n')
    found, problems = commands.load(path, reserved=lambda phrase: phrase in {"stop", "sleep"})
    assert list(found) == ["fine"] and len(problems) == 2 and "reserved" in problems[0]


def test_too_many_commands_are_cut(tmp_path):
    lines = "\n".join(f'"cmd {n}" = "ls"' for n in range(80))
    found, problems = commands.load(write(tmp_path, f"[commands]\n{lines}\n"))
    assert len(found) == commands.MAX_COMMANDS and any("at most" in p for p in problems)


def test_a_file_that_others_can_write_is_not_trusted(tmp_path):
    """The commands run as you when you speak, so a file another user could change is refused."""
    path = write(tmp_path, '[commands]\n"good" = "ls"\n')
    path.chmod(0o666)
    found, problems = commands.load(path)
    assert found == {} and len(problems) == 1 and "writable by other users" in problems[0]
    path.chmod(0o644)
    assert commands.load(path)[0] == {"good": ["ls"]}

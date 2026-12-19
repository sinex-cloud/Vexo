"""The completion scripts list every command and option the real parser has."""

import subprocess

import pytest

from vexo import cli, completion


def parser_commands():
    return completion._commands(cli.build_parser())


@pytest.mark.parametrize("shell", ["bash", "zsh", "fish"])
def test_every_command_is_completed(shell):
    text = completion.script(shell, cli.build_parser())
    assert all(name in text for name in parser_commands())
    assert "completion" in text and "mic-check" in text and "doctor" in text


def test_options_and_choices_are_completed():
    text = completion.script("bash", cli.build_parser())
    assert '--json' in text and 'doctor) opts="--json"' in text
    assert 'completion) opts="bash zsh fish"' in text
    assert "-l json" in completion.script("fish", cli.build_parser())


def test_zsh_loads_the_bash_helper_first():
    assert completion.script("zsh", cli.build_parser()).startswith("autoload -U +X bashcompinit")


def test_an_unknown_shell_is_refused():
    with pytest.raises(ValueError):
        completion.script("powershell", cli.build_parser())


def test_the_bash_script_is_valid_bash():
    text = completion.script("bash", cli.build_parser())
    assert subprocess.run(["bash", "-n"], input=text, text=True).returncode == 0


def test_the_command_prints_the_script(capsys):
    cli.main(["completion", "fish"])
    assert capsys.readouterr().out.startswith("complete -c vexo -f")

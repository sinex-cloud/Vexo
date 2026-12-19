"""Shell completion scripts for `vexo`, written from the real argument parser so they never go out of date."""

import argparse


def _commands(parser: argparse.ArgumentParser) -> dict[str, tuple[str, list[str]]]:
    """Each subcommand: its help text and its options (like --json) and fixed choices (like bash)."""
    found = {}
    for action in parser._actions:  # noqa: SLF001 - argparse has no public way to list subcommands
        if isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
            helps = {a.dest: a.help or "" for a in action._choices_actions}  # noqa: SLF001
            for name, sub in action.choices.items():
                words = [o for a in sub._actions for o in a.option_strings if o not in ("-h", "--help")]  # noqa: SLF001
                words += [c for a in sub._actions for c in (a.choices or [])]  # noqa: SLF001
                found[name] = (helps.get(name, ""), words)
    return found


def script(shell: str, parser: argparse.ArgumentParser) -> str:
    """The completion script for "bash", "zsh" or "fish"."""
    commands = _commands(parser)
    if shell in ("bash", "zsh"):
        cases = "\n".join(f"        {name}) opts=\"{' '.join(words)}\" ;;" for name, (_, words) in commands.items() if words)
        body = f'''_vexo() {{
    local cur=${{COMP_WORDS[COMP_CWORD]}} opts=""
    if [ "$COMP_CWORD" -eq 1 ]; then
        opts="{' '.join(commands)} --version --help"
    else
        case "${{COMP_WORDS[1]}}" in
{cases}
        esac
    fi
    COMPREPLY=($(compgen -W "$opts" -- "$cur"))
}}
complete -F _vexo vexo
'''
        return ("autoload -U +X bashcompinit && bashcompinit\n" if shell == "zsh" else "") + body
    if shell == "fish":
        lines = ["complete -c vexo -f"]
        for name, (help_text, words) in commands.items():
            lines.append(f"complete -c vexo -n __fish_use_subcommand -a {name} -d '{help_text.replace(chr(39), '')}'")
            for word in words:
                flag = f"-l {word[2:]}" if word.startswith("--") else f"-a {word}"
                lines.append(f"complete -c vexo -n '__fish_seen_subcommand_from {name}' {flag}")
        return "\n".join(lines) + "\n"
    raise ValueError(f"no completion script for {shell}")

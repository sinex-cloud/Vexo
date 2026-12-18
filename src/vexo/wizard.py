"""`vexo setup`: a first run that checks everything, records your voice and starts Vexo at login.

Every step asks first and can be skipped. It only prints advice for the AI choice: it never edits your config for you."""

from collections.abc import Callable

from vexo import doctor

_CONFIG = "In ~/.config/vexo/config.toml add:\n"
AI_ADVICE = {
    "claude": "Nothing to set up. Make sure you are signed in: run `claude`.",
    "openrouter": _CONFIG + '    provider = "openrouter"\n    openai_model = "<a model name from openrouter.ai/models>"\n'
                  "then export OPENROUTER_API_KEY=<your key> (a free key is enough to try it).",
    "gemini": _CONFIG + '    provider = "gemini"\n    openai_model = "<a Gemini model name>"\n'
              "then export GEMINI_API_KEY=<your key from aistudio.google.com>.",
    "ollama": _CONFIG + '    provider = "ollama"\n    openai_model = "<a model you pulled that can use tools and images>"\n'
              "and make sure `ollama serve` is running.",
    "openai": _CONFIG + '    provider = "openai"\n    openai_model = "<a model name>"\nthen export OPENAI_API_KEY=<your key>.',
}


def _yes(ask: Callable[[str], str], question: str, default: bool = True) -> bool:
    answer = ask(f"{question} [{'Y/n' if default else 'y/N'}] ").strip().lower()
    return default if not answer else answer.startswith("y")


def run(ask: Callable[[str], str] = input, say: Callable[[str], None] = print, *, mic: Callable[[], None],
        enroll: Callable[[], None], enrolled: Callable[[], bool], install: Callable[[], str],
        checks: Callable[[], list] = doctor.check_all, models: Callable[[Callable, Callable], bool] | None = None) -> int:
    """Returns 0 when everything is ready, 1 when something must be fixed first."""
    say("Vexo setup. Every step asks first.\n\n1. Checking your system")
    results = checks()
    broken = [c for c in results if c.status == doctor.FAIL]
    for c in results:
        if c.status != doctor.OK:
            say(f"  [{c.status}] {c.name}: {c.detail}" + (f"\n         fix: {c.fix}" if c.fix else ""))
    if broken:
        say(f"\n{len(broken)} required thing(s) are missing. Fix them, then run `vexo setup` again.")
        return 1
    say("  everything required is there.\n\n2. Models")
    if models is not None and not models(ask, say):
        say("  not downloaded: Vexo cannot listen without them. Run `vexo setup` again when you are ready.")
        return 1
    say("\n3. Microphone")
    if _yes(ask, "Test the microphone now (5 seconds)?"):
        mic()
    say("\n4. Your voice")
    if enrolled():
        say("  your voice is enrolled. (Run `vexo enroll` to record it again.)")
    elif _yes(ask, "Record your voice now, so only you can wake Vexo?"):
        enroll()
    else:
        say("  skipped: until you run `vexo enroll`, anyone can wake it.")
    say("\n5. Which AI should do the hard tasks?  " + ", ".join(AI_ADVICE))
    choice = ask("AI [claude] ").strip().lower() or "claude"
    say("  " + AI_ADVICE.get(choice, f"unknown choice '{choice}'; see the README, 'Choose your AI'."))
    say("\n6. Start at login")
    if _yes(ask, "Start Vexo in the background at every login?"):
        say("  " + install())
    say('\nDone. Say "Hey Vexo, open the browser". `vexo doctor` checks things again at any time.')
    return 0

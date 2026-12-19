"""The `vexo` command: argument parsing and the short one-shot commands.

The always-on listening loop is in runner.py."""

import argparse
import os
import shlex
import signal
import subprocess
import sys
import time

from vexo import fastlane
from vexo.config import settings


def cmd_say(text: str, dry_run: bool = False) -> None:
    chain = fastlane.match_all(text)
    steps = [a for a, _ in chain.steps] if chain else [fastlane.match(text)]  # a chain, or one command
    if None in steps or any(a.name in ("stop", "mute", "unmute") for a in steps):
        print(f"not a fast command: {text!r}")
        return
    for action in steps:
        if dry_run:
            program = f" ({shlex.join(fastlane.custom_command(action.arg))})" if action.name == "custom" else ""
            print(f"would run: {action.name} {action.arg}".rstrip() + program)
        elif not (result := fastlane.execute(action)):
            print(f"stopped: {action.name} {action.arg}".rstrip() + " did not work" if len(steps) > 1
                  else f"not a fast command: {text!r}")
            return
        else:  # a command that answers (the time, the battery) says the answer
            print(result if isinstance(result, str) else f"done: {action.name} {action.arg}".rstrip())
    if chain and chain.rest:
        print(f"then the AI would get: {chain.rest!r}")


def cmd_listen_once() -> None:
    from vexo import audio, speech

    speech.load()
    is_speech = audio.speech_detector()
    print("Speak now.", flush=True)
    mic = audio.frames()
    pcm = audio.record_utterance(mic, is_speech, silence=settings["silence"])
    mic.close()
    if pcm is None:
        print("Heard nothing.")
        return
    start = time.monotonic()
    text = speech.transcribe(pcm)
    print(f"heard {text!r} ({time.monotonic() - start:.2f}s to transcribe)")
    if text:
        cmd_say(text)

def cmd_mic() -> None:
    """Say something for 5 seconds; it reports whether the level is right."""
    import numpy as np

    from vexo import audio

    print("Say 'Hey Vexo, open the browser' a few times in your normal voice (5 seconds)...", flush=True)
    mic = audio.frames()
    pcm = np.concatenate([next(mic) for _ in range(int(5 * audio.RATE / audio.FRAME))])
    mic.close()
    print(audio.mic_verdict(pcm))

def cmd_setup() -> None:
    """The first-run guide: check, microphone, voice, AI choice, start at login."""
    from vexo import models, service, wake, wizard

    sys.exit(wizard.run(mic=cmd_mic, enroll=wake.enroll, enrolled=wake.VOICE_FILE.exists,
                        install=lambda: service.install(now=True),
                        models=lambda ask, say: models.ensure(ask, say, True)))


def cmd_download_models(yes: bool) -> None:
    """Download the models Vexo needs, after asking (or without asking, with --yes)."""
    from vexo import models

    if not models.missing():
        print("All models are already downloaded.")
        return
    if not models.ensure((lambda prompt: "y") if yes else input, print, True):
        sys.exit("vexo: the models were not downloaded")
    print("Done.")


def cmd_config() -> None:
    """Every setting in use, marking the ones you changed, and any mistakes found in the file."""
    from vexo import config

    defaults = config._DEFAULTS
    for key, value in settings.items():
        print(f"{key} = {value!r}" + ("" if value == defaults[key] else "   (changed)"))
    print(f"\nfile: {config.CONFIG_FILE}" + ("" if config.CONFIG_FILE.exists() else " (not created yet)"))
    for problem in config.problems:
        print(f"warning: {problem}")

def _tell_running(sig: int) -> None:
    from vexo import status

    try:
        os.kill(int(status.pid_file().read_text()), sig)
    except (OSError, ValueError):
        sys.exit("vexo: not running")


def cmd_stop() -> None:
    """What the stop shortcut runs: tells the running Vexo to stop and sleep."""
    _tell_running(signal.SIGUSR1)


def cmd_wake() -> None:
    """What the wake shortcut runs: Vexo listens now, no wake phrase needed (your voice is still checked)."""
    _tell_running(signal.SIGUSR2)


def cmd_status() -> None:
    """Is Vexo running, what is it doing, and what did it last say."""
    import json
    import time

    from vexo import status
    from vexo.config import settings

    try:
        os.kill(int(status.pid_file().read_text()), 0)  # signal 0 only asks whether the process exists
    except (OSError, ValueError):
        sys.exit("vexo: not running")
    try:
        state = json.loads(status.state_file().read_text())
    except (OSError, ValueError):
        state = {}
    now = time.time()
    line = f"vexo: running, {state.get('mode', 'unknown')}"
    if state.get("mode") in ("listening", "asking") and state.get("until", 0) > now:
        line += f", awake for {state['until'] - now:.0f} more seconds"
    print(line)
    if state.get("text") and state.get("text_until", 0) > now:
        print(f"last said: {state['text']}")
    model = settings["claude_model"] if settings["provider"] == "claude" else settings["openai_model"]
    print(f"provider: {settings['provider']} ({model})")


def cmd_mic_check() -> None:
    import numpy as np

    from vexo import miccheck, speech, wake

    speech.load()
    wake.embed(np.zeros(16000, np.int16))  # load the voice model before the first prompt
    attempts = miccheck.run(wake.from_the_microphone(), speech.transcribe)
    if not sys.stdin.isatty():
        return
    for text in miccheck.misheard(attempts):
        question = f'The speech model wrote {text!r} when you said "Hey Vexo". Count that as a wake? [y/N] '
        if input(question).strip().lower() == "y":
            print("Remembered." if wake.learn_spelling(text) else "Not kept: too common, already known, or the list is full.")


def _version() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("vexo-assistant")
    except PackageNotFoundError:
        return "unknown"

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="vexo")
    p.add_argument("--version", action="version", version=f"vexo {_version()}")
    sub = p.add_subparsers(dest="cmd", required=True)
    dl = sub.add_parser("download-models", help="download the speech and voice-check models (asks first)")
    dl.add_argument("--yes", action="store_true", help="do not ask")
    sub.add_parser("setup", help="first run: check everything, record your voice, start at login")
    say = sub.add_parser("say", help="run one fast command from text")
    say.add_argument("--dry-run", action="store_true", help="only show what it would run")
    say.add_argument("text", nargs="+")
    sub.add_parser("once", help="listen for one sentence and run it")
    sub.add_parser("enroll", help="record your voice for the voice check")
    sub.add_parser("stop", help="tell the running Vexo to stop and sleep (bind it to a key)")
    sub.add_parser("wake", help="make the running Vexo listen now, without the wake phrase (bind it to a key)")
    sub.add_parser("status", help="show whether Vexo is running and what it is doing")
    sub.add_parser("mic", help="check the microphone level for 5 seconds")
    sub.add_parser("mic-check", help="say 'Hey Vexo' 10 times and see how often it would wake, and why not")
    doc = sub.add_parser("doctor", help="check that everything Vexo needs is installed and working")
    doc.add_argument("--json", action="store_true", help="print the results as JSON")
    install = sub.add_parser("install-service", help="start Vexo at every login (a systemd user service)")
    install.add_argument("--now", action="store_true", help="also enable and start it right away")
    install.add_argument("--force", action="store_true", help="replace a service file Vexo did not write")
    sub.add_parser("uninstall-service", help="stop Vexo and remove the login service")
    overlay = sub.add_parser("install-overlay", help="put the V overlay into Omarchy (needs Omarchy)")
    overlay.add_argument("--now", action="store_true", help="also enable it and restart the Omarchy shell (the bar blinks once)")
    overlay.add_argument("--force", action="store_true", help="replace an overlay folder Vexo did not make")
    sub.add_parser("config", help="show the settings in use and any mistakes in your config file")
    comp = sub.add_parser("completion", help="print a shell completion script (bash, zsh or fish)")
    comp.add_argument("shell", choices=["bash", "zsh", "fish"])
    runner = sub.add_parser("run", help="listen all the time (what the service runs)")
    runner.add_argument("--record", action="store_true", help="save each sentence as audio plus text, to tune on your voice")
    runner.add_argument("--debug", action="store_true", help="also log what you said and extra detail")
    return p


def main(argv: list[str] | None = None) -> None:
    p = build_parser()
    args = p.parse_args(argv)
    if args.cmd == "doctor":
        from vexo import doctor

        sys.exit(doctor.report(doctor.check_all(), args.json))
    elif args.cmd == "install-overlay":
        from vexo import plugin

        try:
            print(plugin.install(args.now, args.force))
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            sys.exit(f"vexo: {e}")
    elif args.cmd == "config":
        cmd_config()
    elif args.cmd == "completion":
        from vexo import completion

        print(completion.script(args.shell, build_parser()), end="")
    elif args.cmd in ("install-service", "uninstall-service"):
        from vexo import service

        try:
            print(service.install(args.now, args.force) if args.cmd == "install-service" else service.uninstall())
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            sys.exit(f"vexo: {e}")
    elif args.cmd == "download-models":
        cmd_download_models(args.yes)
    elif args.cmd == "setup":
        cmd_setup()
    elif args.cmd == "say":
        cmd_say(" ".join(args.text), args.dry_run)
    elif args.cmd == "once":
        cmd_listen_once()
    elif args.cmd == "stop":
        cmd_stop()
    elif args.cmd == "wake":
        cmd_wake()
    elif args.cmd == "status":
        cmd_status()
    elif args.cmd == "mic":
        cmd_mic()
    elif args.cmd == "mic-check":
        cmd_mic_check()
    elif args.cmd == "enroll":
        from vexo import wake

        wake.enroll()
    else:
        from vexo import log, runner

        log.set_debug(args.debug)
        try:
            runner.run(args.record)
        except KeyboardInterrupt:
            print()  # Ctrl+C is how you quit
        except FileNotFoundError as e:  # a missing tool: say which, not a traceback
            sys.exit(f"vexo: {e}")


if __name__ == "__main__":
    main()

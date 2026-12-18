import argparse
import os
import subprocess
import sys
import time
from typing import NamedTuple

from vexo import desktop, fastlane
from vexo.config import DATA_DIR, settings

RECORDINGS = DATA_DIR / "recordings"
MIC_RETRIES = 3  # reopen a lost microphone this many times before giving up
MIC_RETRY_WAIT = 2.0


def say(text: str) -> None:
    action = fastlane.match(text)
    if action is None or action.name in ("stop", "mute", "unmute") or not fastlane.execute(action):
        print(f"not a fast command: {text!r}")
    else:
        print(f"done: {action.name} {action.arg}".rstrip())


def once() -> None:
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
        say(text)


class Heard(NamedTuple):
    pcm: object  # the audio, None if the microphone ended
    text: str
    spoken_at: float  # when it started
    ended_at: float  # when you stopped, before any waiting for more


def patience(text: str, awake: bool) -> float:
    """Seconds to wait for you to go on, after this sentence. 0 when it is plainly complete."""
    from vexo import speech, wake

    command = wake.strip_wake(text)
    if (command is None and not awake) or command == "":
        return 0  # not for Vexo, or only its name
    if speech.unfinished(text):
        return settings["continue_wait"]
    return 0 if fastlane.match(text if command is None else command) else settings["hold"]


def sentence(mic, is_speech, wait_for_more=None):
    """The next spoken sentence.

    If you pause in the middle, wait_for_more(text) says how many seconds to wait for the rest."""
    import numpy as np

    from vexo import audio, speech

    wait_for_more = wait_for_more or (lambda text: settings["continue_wait"] if speech.unfinished(text) else 0)
    pcm = audio.record_utterance(mic, is_speech, wait=float("inf"), silence=settings["silence"])
    if pcm is None:
        return Heard(None, "", 0.0, 0.0)
    ended_at = time.monotonic()
    spoken_at = ended_at - len(pcm) / audio.RATE
    text = speech.transcribe(pcm)
    for _ in range(5):
        if not (wait := wait_for_more(text)):
            break
        more = audio.record_utterance(mic, is_speech, wait=wait, silence=settings["silence"])
        if more is None:
            break
        ended_at = time.monotonic()  # you went on: this is where you stopped
        pcm = np.concatenate([pcm, more])
        text = speech.transcribe(pcm)
    return Heard(pcm, text, spoken_at, ended_at)


def mic_verdict(pcm) -> str:
    """Is the microphone level right for speech? Aim for peaks between about -12 and -3 dB."""
    import numpy as np

    loud = np.abs(pcm.astype(np.int32))
    peak = 20 * np.log10(max(int(loud.max()), 1) / 32768)
    clipped = (loud >= 32700).mean() * 100
    if clipped > 0.5 or peak > -3:
        return f"too loud (peak {peak:.0f} dB, {clipped:.1f}% clipped): lower the volume"
    if peak < -18:
        return f"too quiet (peak {peak:.0f} dB): raise the volume"
    return f"good (peak {peak:.0f} dB)"


def mic() -> None:
    """Say something for 5 seconds; it reports whether the level is right."""
    import numpy as np

    from vexo import audio

    print("Say 'Hey Vexo, open the browser' a few times in your normal voice (5 seconds)...", flush=True)
    mic = audio.frames()
    pcm = np.concatenate([next(mic) for _ in range(int(5 * audio.RATE / audio.FRAME))])
    mic.close()
    print(mic_verdict(pcm))


def reading_time(text: str) -> float:
    """Seconds a reply stays on screen; a question stays for as long as it can be answered."""
    from vexo.daemon import is_question

    return settings["ask_window"] if is_question(text) else min(12.0, 3 + 0.35 * len(text.split()))


def announce(text: str) -> None:
    """Show a reply or an error on the overlay; a desktop popup only if the 'popups' setting is on."""
    from vexo import status

    status._safely(status.say, text, reading_time(text))
    if settings["popups"] or not status.overlay_installed():  # no overlay: a popup is the only way to be seen
        desktop.notify(text)
    else:
        desktop.note(text)


def metered(frames, daemon):
    """The same audio frames, while the overlay is told how loud you are (only while awake)."""
    from vexo import status

    for frame in frames:
        if daemon.mode() in ("listening", "asking"):
            status._safely(status.level, status.loudness(frame))
        yield frame


def reopen_mic(attempt: int, daemon):
    """A new microphone stream after the old one ended; gives up after MIC_RETRIES tries in a row."""
    from vexo import audio
    from vexo.log import log

    if attempt > MIC_RETRIES:
        sys.exit("vexo: the microphone stream ended and could not be reopened")
    log.warning(f"the microphone stream ended, reopening ({attempt}/{MIC_RETRIES})")
    time.sleep(MIC_RETRY_WAIT)
    return metered(audio.frames(), daemon)


def run(record: bool = False) -> None:
    import signal

    from vexo import config, status
    from vexo.log import log

    for problem in config.problems:
        log.warning(f"config: {problem}")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # systemd stop: still clean up the bar
    status.publish("starting")
    try:
        status.pid_file().parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        status.pid_file().write_text(str(os.getpid()))
    except OSError:
        pass
    try:
        _listen(record)
    finally:
        status.clear()
        status.pid_file().unlink(missing_ok=True)


def show_config() -> None:
    """Every setting in use, marking the ones you changed, and any mistakes found in the file."""
    from vexo import config

    defaults = config._DEFAULTS
    for key, value in settings.items():
        print(f"{key} = {value!r}" + ("" if value == defaults[key] else "   (changed)"))
    print(f"\nfile: {config.CONFIG_FILE}" + ("" if config.CONFIG_FILE.exists() else " (not created yet)"))
    for problem in config.problems:
        print(f"warning: {problem}")


def stop_running() -> None:
    """What the stop shortcut runs: tells the running Vexo to stop and sleep."""
    import signal

    from vexo import status

    try:
        os.kill(int(status.pid_file().read_text()), signal.SIGUSR1)
    except (OSError, ValueError):
        sys.exit("vexo: not running")


def _listen(record: bool) -> None:
    import signal

    import numpy as np

    from vexo import audio, speech, status, wake
    from vexo.agent import Claude
    from vexo.daemon import Daemon
    from vexo.log import log

    speech.load()
    is_speech = audio.speech_detector()
    agent = Claude()
    agent.on_step = lambda text: status._safely(status.step, text)
    daemon = Daemon(agent, notify=announce, verbose=record, publish=status.publish)
    signal.signal(signal.SIGUSR1, lambda *_: daemon.stop_now())  # the stop shortcut
    agent.warm_up(announce)  # so the first request does not wait for it
    if wake.VOICE_FILE.exists():
        wake.embed(np.zeros(16000, np.int16))  # load now, not on first use
    else:
        log.warning("no voice enrolled, anyone can wake it ('vexo enroll')")
    if record:
        log.warning(f"saving every sentence in {RECORDINGS} (delete it when done)")
    announce("Ready")
    status.publish("sleeping")
    mic = metered(audio.frames(), daemon)
    lost = 0
    while True:
        pcm, text, spoken_at, ended_at = sentence(mic, is_speech, lambda text: patience(text, daemon.is_open()))
        if pcm is None:  # the microphone stream ended (unplugged, or PipeWire restarted): try to reopen it
            lost += 1
            mic = reopen_mic(lost, daemon)
            continue
        lost = 0
        if record:
            audio.save(pcm, text, RECORDINGS)
        if text:
            def owner(follow_up=False, pcm=pcm, text=text):
                return wake.is_owner(pcm, follow_up, text)

            daemon.hear(text, owner, spoken_at, ended_at)


def _version() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("vexo-assistant")
    except PackageNotFoundError:
        return "unknown"


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="vexo")
    p.add_argument("--version", action="version", version=f"vexo {_version()}")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("say", help="run one fast command from text").add_argument("text", nargs="+")
    sub.add_parser("once", help="listen for one sentence and run it")
    sub.add_parser("enroll", help="record your voice for the voice check")
    sub.add_parser("stop", help="tell the running Vexo to stop and sleep (bind it to a key)")
    sub.add_parser("mic", help="check the microphone level for 5 seconds")
    doc = sub.add_parser("doctor", help="check that everything Vexo needs is installed and working")
    doc.add_argument("--json", action="store_true", help="print the results as JSON")
    install = sub.add_parser("install-service", help="start Vexo at every login (a systemd user service)")
    install.add_argument("--now", action="store_true", help="also enable and start it right away")
    install.add_argument("--force", action="store_true", help="replace a service file Vexo did not write")
    sub.add_parser("uninstall-service", help="stop Vexo and remove the login service")
    sub.add_parser("config", help="show the settings in use and any mistakes in your config file")
    runner = sub.add_parser("run", help="listen all the time (what the service runs)")
    runner.add_argument("--record", action="store_true", help="save each sentence as audio plus text, to tune on your voice")
    runner.add_argument("--debug", action="store_true", help="also log what you said and extra detail")
    args = p.parse_args(argv)
    if args.cmd == "doctor":
        from vexo import doctor

        sys.exit(doctor.report(doctor.check_all(), args.json))
    elif args.cmd == "config":
        show_config()
    elif args.cmd in ("install-service", "uninstall-service"):
        from vexo import service

        try:
            print(service.install(args.now, args.force) if args.cmd == "install-service" else service.uninstall())
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            sys.exit(f"vexo: {e}")
    elif args.cmd == "say":
        say(" ".join(args.text))
    elif args.cmd == "once":
        once()
    elif args.cmd == "stop":
        stop_running()
    elif args.cmd == "mic":
        mic()
    elif args.cmd == "enroll":
        from vexo import wake

        wake.enroll()
    else:
        from vexo import log

        log.set_debug(args.debug)
        try:
            run(args.record)
        except KeyboardInterrupt:
            print()  # Ctrl+C is how you quit
        except FileNotFoundError as e:  # a missing tool: say which, not a traceback
            sys.exit(f"vexo: {e}")


if __name__ == "__main__":
    main()

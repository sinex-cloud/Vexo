import argparse
import sys
import time

from vexo import fastlane
from vexo.config import settings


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


def run() -> None:
    import numpy as np

    from vexo import audio, speech, wake
    from vexo.agent import Claude
    from vexo.daemon import Daemon

    speech.load()
    is_speech = audio.speech_detector()
    agent = Claude()
    daemon = Daemon(agent)
    agent.warm_up(daemon.notify)  # so the first request does not wait for it
    if wake.VOICE_FILE.exists():
        wake.embed(np.zeros(16000, np.int16))  # load now, not on first use
    else:
        print("vexo: no voice enrolled, anyone can wake it ('vexo enroll')", file=sys.stderr)
    daemon.notify("Ready")
    mic = audio.frames()
    while True:
        pcm = audio.record_utterance(mic, is_speech, wait=float("inf"), silence=settings["silence"])
        if pcm is None:
            sys.exit("vexo: the microphone stream ended")
        spoken_at = time.monotonic() - len(pcm) / audio.RATE
        if text := speech.transcribe(pcm):
            daemon.hear(text, lambda: wake.is_owner(pcm), spoken_at)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="vexo")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("say", help="run one fast command from text").add_argument("text", nargs="+")
    sub.add_parser("once", help="listen for one sentence and run it")
    sub.add_parser("enroll", help="record your voice for the voice check")
    sub.add_parser("run", help="listen all the time (what the service runs)")
    args = p.parse_args(argv)
    if args.cmd == "say":
        say(" ".join(args.text))
    elif args.cmd == "once":
        once()
    elif args.cmd == "enroll":
        from vexo import wake

        wake.enroll()
    else:
        try:
            run()
        except KeyboardInterrupt:
            print()  # Ctrl+C is how you quit


if __name__ == "__main__":
    main()

import argparse
import sys
import time

from vexo import fastlane
from vexo.config import DATA_DIR, settings

RECORDINGS = DATA_DIR / "recordings"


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


def sentence(mic, is_speech, may_join=lambda text: True):
    """The next spoken sentence as (audio, text, when it was spoken).

    One that a pause cut in the middle is joined to the rest, if may_join(text) says it is worth waiting."""
    import numpy as np

    from vexo import audio, speech

    pcm = audio.record_utterance(mic, is_speech, wait=float("inf"), silence=settings["silence"])
    if pcm is None:
        return None, "", 0.0
    spoken_at = time.monotonic() - len(pcm) / audio.RATE
    text = speech.transcribe(pcm)
    for _ in range(3):
        if not (speech.unfinished(text) and may_join(text)):
            break
        more = audio.record_utterance(mic, is_speech, wait=settings["continue_wait"], silence=settings["silence"])
        if more is None:
            break
        pcm = np.concatenate([pcm, more])
        text = speech.transcribe(pcm)
    return pcm, text, spoken_at


def run(record: bool = False) -> None:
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
    if record:
        print(f"vexo: saving every sentence in {RECORDINGS} (delete it when done)", file=sys.stderr)
    daemon.notify("Ready")
    mic = audio.frames()
    while True:
        pcm, text, spoken_at = sentence(
            mic, is_speech, lambda text: daemon.is_open() or wake.strip_wake(text) is not None)
        if pcm is None:
            sys.exit("vexo: the microphone stream ended")
        if record:
            audio.save(pcm, text, RECORDINGS)
        if text:
            daemon.hear(text, lambda follow_up=False: wake.is_owner(pcm, follow_up, text), spoken_at)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="vexo")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("say", help="run one fast command from text").add_argument("text", nargs="+")
    sub.add_parser("once", help="listen for one sentence and run it")
    sub.add_parser("enroll", help="record your voice for the voice check")
    sub.add_parser("run", help="listen all the time (what the service runs)").add_argument(
        "--record", action="store_true", help="save each sentence as audio plus text, to tune on your voice")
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
            run(args.record)
        except KeyboardInterrupt:
            print()  # Ctrl+C is how you quit


if __name__ == "__main__":
    main()

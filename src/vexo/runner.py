"""The always-on loop behind `vexo run`: listen, transcribe, hand each sentence to the Daemon.

Only code that runs while Vexo is listening lives here. The one-shot commands are in cli.py."""

import os
import signal
import sys
import time
from typing import NamedTuple

from vexo import desktop, fastlane
from vexo.config import DATA_DIR, settings
from vexo.log import debug_on

RECORDINGS = DATA_DIR / "recordings"
MIC_RETRIES = 3  # reopen a lost microphone this many times before giving up
MIC_RETRY_WAIT = 2.0
MAX_FAILURES = 10  # failed sentences in a row before the service stops and systemd restarts it


class Heard(NamedTuple):
    pcm: object  # the audio, None if the microphone ended
    text: str
    spoken_at: float  # when it started
    ended_at: float  # when you stopped, before any waiting for more

TELL_SECONDS = 1.6  # how long "Vexo: Float window" stays after a command Vexo ran itself
STOP_SECONDS = 2.0  # a "stop" said after a half sentence is short; longer speech is a sentence


def _is_stop(text: str) -> bool:
    return bool((action := fastlane.match(text)) and action.name == "stop")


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
        if len(more) <= STOP_SECONDS * audio.RATE and _is_stop(said := speech.transcribe(more)):
            return Heard(more, said, ended_at - len(more) / audio.RATE, ended_at)  # stop cancels the half sentence
        pcm = np.concatenate([pcm, more])
        text = speech.transcribe(pcm)
    return Heard(pcm, text, spoken_at, ended_at)

def reading_time(text: str) -> float:
    """Seconds a reply stays on screen; a question stays for as long as it can be answered."""
    from vexo.daemon import is_question

    return settings["ask_window"] if is_question(text) else min(12.0, 3 + 0.35 * len(text.split()))

def announce(text: str) -> None:
    """Show a reply or an error on the overlay; a desktop popup only if the 'popups' setting is on."""
    from vexo import status

    status._safely(status.say, text, reading_time(text), status.working_by())
    if settings["popups"] or not status.overlay_installed():  # no overlay: a popup is the only way to be seen
        desktop.notify(text)
    else:
        desktop.note(text)

def tell(text: str) -> None:
    """Show, for a moment, what Vexo itself just did, so you can tell it from the AI's work."""
    from vexo import status

    status._safely(status.say, text, TELL_SECONDS, "Vexo")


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
    from vexo import config, models, status
    from vexo.log import log

    if not models.ensure(input, print, sys.stdin.isatty()):
        sys.exit("vexo: the models are missing")

    for problem in config.problems:
        log.warning(f"config: {problem}")
    try:
        config.private_dir(DATA_DIR, tighten_files=True)  # an older Vexo left it open to other users on the machine
    except OSError as e:
        log.warning(f"could not make {DATA_DIR} private: {e}")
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

def _listen(record: bool) -> None:
    import numpy as np

    from vexo import audio, providers, speech, status, wake
    from vexo.daemon import Daemon
    from vexo.log import log

    speech.load()
    is_speech = audio.speech_detector()
    agent = providers.create()
    agent.on_step = lambda text: status._safely(status.step, text)
    if settings["attach_screen"]:
        agent.look = desktop.look
    ai = providers.label()
    daemon = Daemon(agent, notify=announce, verbose=record or debug_on(),
                    publish=lambda mode, left=0: status.publish(mode, left, ai if mode == "working" else ""),
                    watch_windows=fastlane.watch_windows, tell=tell)
    signal.signal(signal.SIGUSR1, lambda *_: daemon.stop_now())  # the stop shortcut
    signal.signal(signal.SIGUSR2, lambda *_: daemon.wake_now())  # the wake shortcut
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
    lost = failures = 0
    while True:
        try:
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
            failures = 0
        except Exception as e:  # noqa: BLE001 - one bad sentence must not end a service that runs all day
            failures += 1
            log.error(f"listening failed ({failures}/{MAX_FAILURES}): {type(e).__name__}: {e}")
            if failures >= MAX_FAILURES:
                sys.exit("vexo: listening keeps failing, so it stops here and systemd can start it fresh")

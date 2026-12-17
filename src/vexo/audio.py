"""Microphone frames and finding where a sentence ends."""

import math
import queue
import subprocess
import threading
from collections import deque
from collections.abc import Callable, Iterator

import numpy as np

RATE = 16000
FRAME = 1280  # 80 ms


def frames() -> Iterator[np.ndarray]:
    """int16 frames from the default microphone; ends if the recorder dies.

    Read ahead on another thread, so nothing is lost while a sentence is being transcribed."""
    proc = subprocess.Popen(
        ["pw-record", "--raw", "--rate", str(RATE), "--channels", "1", "--format", "s16", "-"],
        stdout=subprocess.PIPE,
    )
    ahead: queue.Queue = queue.Queue()

    def read() -> None:
        while len(data := proc.stdout.read(FRAME * 2)) == FRAME * 2:
            ahead.put(np.frombuffer(data, np.int16))
        ahead.put(None)

    threading.Thread(target=read, daemon=True).start()
    try:
        while (frame := ahead.get()) is not None:
            yield frame
    finally:
        proc.kill()
        proc.wait()


def speech_detector() -> Callable[[np.ndarray], bool]:
    """Silero voice detection, the copy that ships with faster-whisper."""
    from faster_whisper.vad import get_vad_model

    model = get_vad_model()
    recent = np.zeros(4096, np.float32)  # 8 model windows of 512 samples

    def is_speech(frame: np.ndarray) -> bool:
        nonlocal recent
        recent = np.concatenate([recent[len(frame):], frame.astype(np.float32) / 32768])
        return float(np.max(model(recent)[-3:])) > 0.5

    return is_speech


def record_utterance(
    frames: Iterator[np.ndarray],
    is_speech: Callable[[np.ndarray], bool],
    wait: float = 8.0,
    silence: float = 0.3,
    limit: float = 30.0,
) -> np.ndarray | None:
    """One spoken sentence, or None if nothing was said within `wait` seconds."""
    seconds = FRAME / RATE
    quiet_needed = math.ceil(silence / seconds)
    before = deque(maxlen=4)  # so the first word is not cut off
    said: list[np.ndarray] = []
    waited = quiet = 0
    for frame in frames:
        talking = is_speech(frame)
        if not said:
            before.append(frame)
            if talking:
                said = list(before)
            else:
                waited += 1
                if waited * seconds >= wait:
                    return None
            continue
        said.append(frame)
        quiet = 0 if talking else quiet + 1
        if quiet >= quiet_needed or len(said) * seconds >= limit:
            break
    return np.concatenate(said) if said else None

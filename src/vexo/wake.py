"""The "Hey Vexo" phrase, and checking it is the owner who said it."""

import hashlib
import re
import sys
import urllib.request
from difflib import SequenceMatcher

import numpy as np

from vexo.config import DATA_DIR, private_dir, settings
from vexo.log import debug_on as log_debug
from vexo.log import log

VOICE_FILE = DATA_DIR / "voice.npy"
MODEL_FILE = DATA_DIR / "speaker.onnx"
MODEL_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/"
             "speaker-recongition-models/wespeaker_en_voxceleb_resnet34_LM.onnx")
_LEADS = {"hey", "hay", "hei", "hi", "ay", "ey", "eh"}  # the ways Whisper writes "hey", also when its start is clipped
_extractor = None


def strip_wake(text: str) -> str | None:
    """The command after the wake phrase ("" if none), or None if not addressed. Both words are needed ("Hey Vexo"):
    the name alone, or "okay Vexo", is what people say when they talk about it."""
    *lead, name = settings["wake"].lower().split()
    words = list(re.finditer(r"[\w']+", text))
    if not words:
        return None
    if lead and words[0][0].lower() not in _LEADS:
        return None
    start = 1 if lead else 0
    best, end = 0.65, None  # how close a spelling must be
    for count in (1, 2):  # Whisper may split the name: "vex oh"
        part = words[start:start + count]
        if len(part) == count:
            score = SequenceMatcher(None, "".join(w[0] for w in part).lower(), name).ratio()
            if score > best:
                best, end = score, part[-1].end()
    return None if end is None else text[end:].lstrip(" ,.!?:;-")


MODEL_SHA256 = "ce2c5db3fb2c438f1d58de35577c951bc27ea0d41ef74968de4a480a1a59e39b"  # the file the project was tested with


def _sha256(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download_model() -> None:
    """Fetch the speaker model once, and refuse a file that is not the expected one."""
    if MODEL_FILE.exists():
        return
    log.info(f"downloading the speaker model (about 26 MB, one time) from {MODEL_URL}")
    private_dir(DATA_DIR)
    part = MODEL_FILE.with_suffix(".part")
    try:
        urllib.request.urlretrieve(MODEL_URL, part)
    except OSError as e:
        part.unlink(missing_ok=True)
        raise RuntimeError(
            f"could not download the speaker model ({e}). Check the network, or place the file at {MODEL_FILE}") from None
    if _sha256(part) != MODEL_SHA256:
        part.unlink(missing_ok=True)
        raise RuntimeError("the downloaded speaker model does not match the expected checksum, so it was deleted")
    part.rename(MODEL_FILE)


def embed(pcm: np.ndarray) -> np.ndarray:
    """A fingerprint of the voice in this audio."""
    global _extractor
    if _extractor is None:
        import sherpa_onnx

        download_model()
        _extractor = sherpa_onnx.SpeakerEmbeddingExtractor(
            sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(MODEL_FILE)))
    stream = _extractor.create_stream()
    stream.accept_waveform(sample_rate=16000, waveform=pcm.astype(np.float32) / 32768)
    stream.input_finished()
    return np.array(_extractor.compute(stream))


def _unit(v: np.ndarray) -> np.ndarray:
    return v / np.linalg.norm(v)


SHORT_WORDS = 3  # a wake or a reply this short is judged by short_wake_threshold or short_threshold


def voice_score(pcm: np.ndarray) -> float | None:
    """How much this audio sounds like the enrolled voice (about 0 to 1), or None if no voice is enrolled."""
    if not VOICE_FILE.exists():
        return None
    return float(_unit(np.load(VOICE_FILE)) @ _unit(embed(pcm)))


def wake_threshold(heard: str) -> float:
    """The score a wake needs. "Hey Vexo" alone is a second of speech, which the voice model scores lower."""
    threshold = settings["speaker_threshold"]
    if 0 < len(heard.split()) <= SHORT_WORDS:
        threshold = min(threshold, settings["short_wake_threshold"])
    return threshold


def is_owner(pcm: np.ndarray, follow_up: bool = False, heard: str = "") -> bool:
    """True when no voice has been enrolled. A follow-up is a sentence spoken while awake."""
    if (score := voice_score(pcm)) is None:
        return True
    if not follow_up:
        threshold = wake_threshold(heard)
    else:  # a word or two gives the voice model little to work on, so a short reply is judged more gently
        threshold = settings["follow_up_threshold"]
        if 0 < len(heard.split()) <= SHORT_WORDS:
            threshold = min(threshold, settings["short_threshold"])
    ok = score >= threshold
    shown = "" if ok else (f" (ignored) {heard!r}" if log_debug() else " (ignored)")
    loudness = np.abs(pcm.astype(np.int32))
    peak = max(int(loudness.max()), 1)
    clipped = " (too loud: lower the mic volume)" if (loudness >= 32700).mean() > 0.01 else ""
    log.info(f"voice match {score:.2f}, level {20 * np.log10(peak / 32768):.0f} dB{clipped}{shown}")
    return ok


ENROLL_NORMAL = [
    "Hey Vexo, close this.", "Hey Vexo, open the browser.", "Hey Vexo, scroll down.",
    "Hey Vexo, workspace three.", "Hey Vexo, what is on my screen?",
    "Hey Vexo, reply that I will be there soon.",
    "Scroll down.", "Go back.", "Open a new tab.", "Close this tab.",  # no wake phrase, short
    "Yes.", "No.", "Stop.",  # one word gives the voice model little to work on, so these get their own samples
]
ENROLL_QUIET = [  # a voice print made only from normal speech missed 6 of 16 quiet "Hey Vexo" in a real test
    "Hey Vexo.", "Hey Vexo.", "Hey Vexo.", "Hey Vexo, scroll down.", "Hey Vexo, open the browser.", "Yes.", "No.",
]


def from_the_microphone():
    """A function that records one sentence from the microphone."""
    from vexo import audio

    is_speech = audio.speech_detector()

    def record(sentence: str):
        mic = audio.frames()
        try:
            return audio.record_utterance(mic, is_speech, wait=20, silence=0.8)
        finally:
            mic.close()

    return record


def enroll(record=None, say=print) -> None:
    """Saves your voice print: the mean of your voice in normal speech, short answers and quiet speech."""
    embed(np.zeros(16000, np.int16))  # load the model before recording starts
    record = record or from_the_microphone()
    prompts = [(s, "") for s in ENROLL_NORMAL] + [(s, "quietly") for s in ENROLL_QUIET]
    prints = []
    for n, (sentence, how) in enumerate(prompts, 1):
        if how and not any(h for _, h in prompts[:n - 1]):
            say("Now the same kind of thing quietly, as you would late at night or from further away.")
        say(f"{n}/{len(prompts)} say{' ' + how if how else ''}: {sentence}")
        pcm = record(sentence)
        if pcm is None:
            sys.exit("Heard nothing. Check the microphone and run 'vexo enroll' again.")
        prints.append(_unit(embed(pcm)))
    private_dir(VOICE_FILE.parent)
    np.save(VOICE_FILE, np.mean(prints, axis=0))
    VOICE_FILE.chmod(0o600)
    say("Voice saved. No audio was kept.")

"""Speech to text, on this machine."""

import ctypes
import importlib.util
import re
import sys
from pathlib import Path

import numpy as np

from vexo.config import settings

HOTWORDS = "Vexo, workspace, scroll"  # words Whisper should expect


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", "", text).lower().split())


_words = _plain(HOTWORDS).split()
# What Whisper invents when it hears silence or noise, or what the user says to himself.
_JUNK = {
    "you", "thank you", "thank you very much", "thanks", "thanks for watching", "bye",
    "byebye", "bye bye", "okay", "yeah", "so", "um", "uh", "vexo", "eh", "hmm", "mm", "mhm",
    "mmhmm", "huh", "ah", "oh", "uh huh", "good", "great", "nice", "cool", "okay good", "okay great",
    "okay cool", "okay nice",
    *(" ".join(_words[:n]) for n in range(1, len(_words) + 1)),  # Whisper repeats its hotwords
}
# A sentence that ends on one of these was cut off by a pause.
_DANGLING = {
    "the", "a", "an", "to", "for", "with", "and", "or", "of", "by", "from", "into", "then",
    "but", "my", "your", "if", "than",
}
_model = None


def unfinished(text: str) -> bool:
    """True when the sentence stops where a person would still be talking."""
    text = text.strip()
    words = re.findall(r"[\w']+", text.lower())
    return text.endswith(("...", "\u2026", ",")) or bool(words and words[-1] in _DANGLING)


def clean(text: str) -> str:
    text = text.strip()
    sentences = [_plain(s) for s in re.split(r"[.!?]+", text)]
    if all(not s or s in _JUNK for s in sentences) or re.fullmatch(r"[\[(*].*[\])*]", text):
        return ""
    return text


def _transcribe(model, audio: np.ndarray) -> str:
    segments, _ = model.transcribe(
        audio, language="en", beam_size=1, condition_on_previous_text=False, hotwords=HOTWORDS
    )
    return " ".join(  # skip what Whisper itself doubts is speech
        s.text.strip() for s in segments if not (s.no_speech_prob > 0.6 and s.avg_logprob < -0.8))


def model_name(device: str) -> str:
    """"auto" picks the more accurate model only where it stays fast."""
    if settings["speech_model"] != "auto":
        return settings["speech_model"]
    return "small.en" if device == "cuda" else "base.en"


def _preload_gpu_libraries() -> None:
    """The NVIDIA libraries installed by "uv sync --extra gpu" are not on the search path."""
    spec = importlib.util.find_spec("nvidia")
    for root in spec.submodule_search_locations if spec else []:
        # cublasLt must come before cublas, which needs it
        for pattern in ("cublas/lib/libcublasLt.so.*", "cublas/lib/libcublas.so.*", "cudnn/lib/libcudnn*.so.*"):
            for library in sorted(Path(root).glob(pattern)):
                try:
                    ctypes.CDLL(str(library), mode=ctypes.RTLD_GLOBAL)
                except OSError:
                    pass  # loading the model reports what is really missing


def load():
    """The GPU if it works, else the CPU."""
    global _model
    if _model is None:
        from faster_whisper import WhisperModel

        try:
            _preload_gpu_libraries()
            model = WhisperModel(model_name("cuda"), device="cuda", compute_type="float16")
            _transcribe(model, np.zeros(16000, np.float32))  # missing libraries only show here
        except Exception as e:
            print(f"vexo: GPU unavailable, using the CPU ({e})", file=sys.stderr)
            model = WhisperModel(model_name("cpu"), device="cpu", compute_type="int8")
        _model = model
    return _model


def prepare(pcm: np.ndarray) -> np.ndarray:
    """Float audio, brought up to a good level: Whisper hears quiet speech badly.

    Nothing is changed below -46 dBFS, so a silent room is not turned into loud hiss."""
    audio = pcm.astype(np.float32) / 32768
    peak = float(np.abs(audio).max()) if len(audio) else 0.0
    return audio * (0.9 / peak) if 0.005 <= peak < 0.5 else audio


def transcribe(pcm: np.ndarray) -> str:
    return clean(_transcribe(load(), prepare(pcm)))

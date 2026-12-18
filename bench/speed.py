"""How fast is each speech model on your own saved sentences?

    uv run python bench/speed.py                  # every cached model on the CPU, 40 sentences
    uv run python bench/speed.py cuda small.en    # one model on the GPU

Sentences come from ~/.local/share/vexo/recordings (made with `vexo run --record`).
Only models already downloaded are used; nothing is fetched."""

import statistics
import sys
import time
import wave
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

RECORDINGS = Path.home() / ".local/share/vexo/recordings"


def load_sentences(count: int = 40) -> list[np.ndarray]:
    files = sorted(RECORDINGS.glob("*.wav"))[:: max(1, len(list(RECORDINGS.glob("*.wav"))) // count)][:count]
    out = []
    for f in files:
        with wave.open(str(f)) as w:
            out.append(np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768)
    return out


def run(device: str, name: str, sentences: list[np.ndarray]) -> None:
    t = time.perf_counter()
    model = WhisperModel(name, device=device, compute_type="float16" if device == "cuda" else "int8", local_files_only=True)
    load = time.perf_counter() - t
    list(model.transcribe(sentences[0], language="en", beam_size=1)[0])  # warm-up
    times = []
    for pcm in sentences:
        t = time.perf_counter()
        "".join(s.text for s in model.transcribe(pcm, language="en", beam_size=1, condition_on_previous_text=False)[0])
        times.append(time.perf_counter() - t)
    times.sort()
    print(f"{device:5} {name:9} load {load:5.1f}s  per sentence: median {statistics.median(times):.2f}s  "
          f"p90 {times[int(len(times) * 0.9)]:.2f}s  (n={len(times)})")


if __name__ == "__main__":
    sentences = load_sentences()
    if not sentences:
        sys.exit(f"no recordings in {RECORDINGS}: run 'vexo run --record' first")
    if len(sys.argv) == 3:
        try:
            run(sys.argv[1], sys.argv[2], sentences)
        except RuntimeError as e:  # e.g. the GPU libraries are not installed: uv sync --extra gpu (about 2 GB)
            sys.exit(f"could not run on {sys.argv[1]}: {e}")
    else:
        for model in ("base.en", "small.en"):
            run("cpu", model, sentences)

import numpy as np

from vexo.audio import FRAME, record_utterance


def frames(pattern):  # "s" = speech, "." = silence
    return iter([np.full(FRAME, 1 if c == "s" else 0, np.int16) for c in pattern])


def loud(frame):
    return bool(frame.any())


def test_stops_after_silence():
    it = frames("..sss.....sss")
    pcm = record_utterance(it, loud, silence=0.256)  # 4 quiet frames
    assert pcm is not None


def test_silence_ends_the_sentence_and_keeps_the_start():
    it = frames("." * 20 + "sss" + "." * 8 + "sss")
    pcm = record_utterance(it, loud, silence=0.64)
    assert len(list(it)) == 3
    assert len(pcm) > 11 * FRAME  # includes audio from before speech was detected


def test_nothing_said():
    assert record_utterance(frames("." * 100), loud, wait=2.0) is None

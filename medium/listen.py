"""Film -> sound. Each voice is flattened back into one long line of volumes, and the voices are added together.

    python listen.py film.npy sound.wav
"""
import sys
import wave

import numpy as np

from medium import PLACES_PER_SECOND, load, volume

AUDIO_RATE = 44100


def sound(film):
    """(voices, frames, rows, columns) -> audio. Silence is 0, and every voice at its loudest is 1."""
    return sum(resample(volume(flatten(voice))) for voice in film) / len(film)


def flatten(voice):
    """(frames, rows, columns) -> one line, in the order the places are read."""
    return voice.reshape(-1)


def resample(line):
    """Each audio value is the average of the places that go by in its time."""
    total = np.concatenate([[0], np.cumsum(line, dtype=np.float64)])
    edges = np.arange(0, len(line), PLACES_PER_SECOND / AUDIO_RATE)
    return np.diff(np.interp(edges, np.arange(len(total)), total)) * AUDIO_RATE / PLACES_PER_SECOND


def save(audio, path):
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, AUDIO_RATE, 0, "NONE", ""))
        file.writeframes((audio * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    save(sound(load(sys.argv[1])), sys.argv[2])

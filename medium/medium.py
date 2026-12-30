"""The medium: a grid of characters that is a picture and a sound at once.

A film is an array of whole numbers, shaped (voices, frames, rows, columns).

    colour      which voice it is
    character   how loud the voice is there, from an empty place, which is silent, to "@", which is loudest
    position    when it sounds: a frame is read like a page, left to right, then down, and then comes the next frame

Each voice is an independent part.

look.py turns a film into pictures, listen.py turns it into sound, and export.py puts both in one video.
"""
import numpy as np

VOICES = {"blue": (70, 130, 255), "red": (240, 80, 85), "green": (60, 185, 115), "yellow": (240, 195, 75)}
CHARACTERS = " .-+oO@"                      # a number in the film is a place in this string
LOUDEST = len(CHARACTERS) - 1

ROWS, COLUMNS = 73, 96
ROWS_PER_SECOND = 880
PLACES_PER_SECOND = ROWS_PER_SECOND * COLUMNS
FRAMES_PER_SECOND = ROWS_PER_SECOND / ROWS  # about 12


def volume(film):
    """Characters -> volumes from 0 to 1, in equal steps."""
    return np.asarray(film, np.float32) / LOUDEST


def load(path):
    """Read a film and check that it is one."""
    film = np.load(path)
    if film.ndim != 4 or film.shape[0] != len(VOICES) or film.shape[1] == 0 or film.shape[2:] != (ROWS, COLUMNS):
        raise ValueError(f"a film is ({len(VOICES)}, frames, {ROWS}, {COLUMNS}), not {film.shape}")
    if film.dtype.kind not in "iu" or film.min() < 0 or film.max() > LOUDEST:
        raise ValueError(f"a film holds whole numbers from 0 to {LOUDEST}")
    return film

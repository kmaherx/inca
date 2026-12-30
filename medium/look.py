"""Film -> pictures. Every voice's character is drawn over the others, more solid the louder it is.

    python look.py film.npy picture.png [second]
"""
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from medium import CHARACTERS, COLUMNS, FRAMES_PER_SECOND, ROWS, VOICES, load, volume

SIZE = 10                                   # pixels across one place


def picture(film, frame):
    """One frame as (height, width, red green blue), from 0 to 255."""
    blue, red, green, yellow = film[:, frame]
    return SQUARES[blue, red, green, yellow].swapaxes(1, 2).reshape(ROWS * SIZE, COLUMNS * SIZE, 3)


def squares():
    """What a place looks like for every combination of the four voices' characters."""
    dark = np.ones((SIZE, SIZE, 3), np.float32)
    for colour in VOICES.values():
        light = SHAPES[..., None] * np.array(colour, np.float32) / 255
        dark = dark[..., None, :, :, :] * (1 - light)       # voices mix like light, so overlaps go towards white
    return np.rint(255 * (1 - dark)).astype(np.uint8)


def shape(character):
    """One character in its square, as solid as it is loud."""
    square = Image.new("L", (SIZE, SIZE))
    font = ImageFont.load_default(SIZE * 1.15)
    ImageDraw.Draw(square).text((SIZE / 2, SIZE * 0.85), character, font=font, fill=255, anchor="ms")
    return np.asarray(square, np.float32) / 255 * volume(CHARACTERS.index(character))


SHAPES = np.stack([shape(character) for character in CHARACTERS])
SQUARES = squares()


if __name__ == "__main__":
    second = float(sys.argv[3]) if len(sys.argv) > 3 else 0
    Image.fromarray(picture(load(sys.argv[1]), int(second * FRAMES_PER_SECOND))).save(sys.argv[2])

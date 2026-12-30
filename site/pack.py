"""Get finished films ready for the web page, which lives in kmaherx.github.io/films/.

    python site/pack.py <the page's folder> <prompt>-<model>=<run>=<frame for the still> ...
    python site/pack.py ../kmaherx.github.io/films liked-astra=base_astra_1=332

Writes films/<prompt>-<model>.bin (the film's numbers, gzipped), stills/<prompt>-<model>.png, and shapes.bin.
"""
import gzip
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "medium"))
from medium import CHARACTERS, VOICES, load, volume  # noqa: E402

SHAPE = 48                                  # pixels across a character in shapes.bin; player.js shrinks them to fit


def shapes():
    """Every character as grey pixels, placed in its square as look.py places it."""
    font = ImageFont.load_default(SHAPE * 1.15)
    drawn = []
    for character in CHARACTERS:
        square = Image.new("L", (SHAPE, SHAPE))
        ImageDraw.Draw(square).text((SHAPE / 2, SHAPE * 0.85), character, font=font, fill=255, anchor="ms")
        drawn.append(np.asarray(square))
    return np.stack(drawn).tobytes()


def still(film, frame):
    """One solid pixel for each place, a little brighter than life so that it reads when tiny."""
    dark = 1
    for voice, colour in zip(film, VOICES.values()):
        dark = dark * (1 - volume(voice[frame])[..., None] ** 0.9 * np.array(colour) / 255)
    return Image.fromarray(np.rint(255 * (1 - dark)).astype(np.uint8))


def main(folder, *films):
    folder = Path(folder)
    for part in ("films", "stills"):
        (folder / part).mkdir(parents=True, exist_ok=True)
    (folder / "shapes.bin").write_bytes(shapes())
    for argument in films:
        name, run, frame = argument.split("=")
        film = load(ROOT / "runs" / run / "work/film.npy").astype(np.uint8)
        (folder / f"films/{name}.bin").write_bytes(gzip.compress(film.tobytes(), 9, mtime=0))
        still(film, int(frame)).save(folder / f"stills/{name}.png", optimize=True)


if __name__ == "__main__":
    main(*sys.argv[1:])

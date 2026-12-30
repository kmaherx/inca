"""Film -> one video with its pictures and its sound. Needs ffmpeg.

    python export.py film.npy film.mp4
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from listen import save, sound
from look import SIZE, picture
from medium import COLUMNS, ROWS, ROWS_PER_SECOND, load


def export(film, path):
    with tempfile.TemporaryDirectory() as folder:
        wav = Path(folder) / "sound.wav"
        save(sound(film), wav)
        ffmpeg = subprocess.Popen(command(wav, path), stdin=subprocess.PIPE)
        for frame in range(film.shape[1]):
            ffmpeg.stdin.write(picture(film, frame).tobytes())
        ffmpeg.stdin.close()
        if ffmpeg.wait():
            raise RuntimeError("ffmpeg failed")


def command(wav, path):
    pictures = ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{COLUMNS * SIZE}x{ROWS * SIZE}", "-r", f"{ROWS_PER_SECOND}/{ROWS}", "-i", "-"]
    video = ["-c:v", "libx264", "-preset", "medium", "-crf", "32", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    return ["ffmpeg", "-y", "-loglevel", "error", *pictures, "-i", str(wav), *video, "-c:a", "aac", "-b:a", "192k", str(path)]


if __name__ == "__main__":
    export(load(sys.argv[1]), sys.argv[2])

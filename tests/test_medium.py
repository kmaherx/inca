"""The picture and the sound both come from the film, and from nothing else."""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "medium"))
import listen  # noqa: E402
import look  # noqa: E402
import medium  # noqa: E402


def film(value=0, frames=2):
    return np.full((4, frames, medium.ROWS, medium.COLUMNS), value, np.uint8)


def test_volumes_go_from_silence_to_full_in_equal_steps():
    assert np.allclose(medium.volume(range(7)), np.arange(7) / 6)


def test_an_empty_film_is_black_and_silent():
    assert look.picture(film(), 0).max() == 0 and np.abs(listen.sound(film())).max() == 0


def test_every_voice_at_its_loudest_is_one():
    assert np.allclose(listen.sound(film(medium.LOUDEST)), 1)


def test_places_are_heard_left_to_right_then_down_then_the_next_frame():
    order = np.arange(2 * medium.ROWS * medium.COLUMNS).reshape(2, medium.ROWS, medium.COLUMNS)
    line = listen.flatten(order)
    assert line[1] == order[0, 0, 1] and line[medium.COLUMNS] == order[0, 1, 0] and line[medium.ROWS * medium.COLUMNS] == order[1, 0, 0]


def test_stripes_are_heard_at_their_pitch():
    places = np.arange(12 * medium.ROWS * medium.COLUMNS)
    one = film(frames=12)
    one[0] = (places * 440 / medium.PLACES_PER_SECOND % 1 < 0.5).reshape(one[0].shape) * medium.LOUDEST
    audio = listen.sound(one)
    loudness = np.abs(np.fft.rfft(audio - audio.mean()))
    assert abs(loudness.argmax() * listen.AUDIO_RATE / len(audio) - 440) < 1.5


def test_every_voice_shows_where_they_overlap():
    both = film()
    both[0], both[3] = 3, 5
    blue, yellow = film(), film()
    blue[0], yellow[3] = 3, 5
    together = look.picture(both, 0).astype(int)
    assert (together >= look.picture(blue, 0)).all() and (together >= look.picture(yellow, 0)).all()


@pytest.mark.parametrize("wrong", [np.zeros((3, 2, 73, 96), int), film(7), film().astype(float)])
def test_a_file_that_is_not_a_film_is_refused(tmp_path, wrong):
    np.save(tmp_path / "film.npy", wrong)
    with pytest.raises(ValueError):
        medium.load(tmp_path / "film.npy")

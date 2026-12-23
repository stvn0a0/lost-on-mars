import json
from types import SimpleNamespace

import numpy as np
import pytest

from lostmars.truth import MissingMarks, Marks, lines, load_marks, repeat_gap, truth

KEY = {"a": [9, 0], "b": [9, 5], "c": [9, 0]}


def saved(tmp_path, *marks):
    file = tmp_path / "marks.json"
    file.write_text(json.dumps([dict(id=i, e=e, n=n, yaw=0, status=s, seconds=60) for i, e, n, s in marks]))
    return file


@pytest.fixture
def straight_flight():
    k = np.arange(11.0)
    return SimpleNamespace(number=9, t=100 + k, path_e=10 * k, path_n=0 * k)


def marks_shifted_east_by(shifts):
    return Marks({(9, i): (10.0 * i + s, 0.0) for i, s in shifts.items()}, gaps=[], cant_tell=0)


def test_lines_follow_the_design():
    assert lines(1.2) == (5, 10) and lines(2.0) == (5, 10)
    assert lines(2.4) == (6.0, 10) and lines(3.0) == (7.5, 12.0)


def test_corrected_path_goes_through_marks_and_blends_between(straight_flight):
    e, n, kind = truth(straight_flight, marks_shifted_east_by({0: 2.0, 10: 6.0}))
    assert kind == "corrected path"
    assert np.allclose((e - straight_flight.path_e)[[0, 5, 10]], [2, 4, 6]) and np.allclose(n, 0)


def test_shift_stays_constant_outside_the_marks(straight_flight):
    e, _, _ = truth(straight_flight, marks_shifted_east_by({4: 2.0, 6: 6.0}))
    assert np.allclose((e - straight_flight.path_e)[[0, 4, 6, 10]], [2, 2, 6, 6])


def test_unmarked_flight_says_so(straight_flight):
    e, _, kind = truth(straight_flight, None)
    assert kind == "NASA's path" and np.allclose(e, straight_flight.path_e)
    assert truth(straight_flight, Marks({(12, 0): (0.0, 0.0)}, [], 0))[2] == "NASA's path"


def test_missing_marks_are_named(tmp_path):
    with pytest.raises(MissingMarks, match="b"):
        load_marks(saved(tmp_path, ("a", 0, 0, "ok"), ("c", 0, 0, "ok")), KEY)


def test_no_file_at_all_is_missing_marks(tmp_path):
    with pytest.raises(MissingMarks):
        load_marks(tmp_path / "none.json", KEY)


def test_repeats_are_averaged_and_their_gap_measured(tmp_path):
    m = load_marks(saved(tmp_path, ("a", 0, 0, "ok"), ("b", 50, 1, "ok"), ("c", 3, 4, "ok")), KEY)
    assert repeat_gap(m) == 5.0 and m.spots[(9, 0)] == (1.5, 2.0)


def test_cant_tell_counts_as_present_but_has_no_position(tmp_path):
    m = load_marks(saved(tmp_path, ("a", 0, 0, "ok"), ("b", None, None, "cant_tell"), ("c", 0, 0, "ok")), KEY)
    assert (9, 5) not in m.spots and m.cant_tell == 1

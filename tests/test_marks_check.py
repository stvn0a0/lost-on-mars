import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "marker"))
from check import doubtful  # noqa: E402

ITEMS = [dict(id=i, e0=10.0 * k, n0=0.0) for k, i in enumerate("abcd")]


def mark(i, e, n=1.0, seconds=60, status="ok"):
    return dict(id=i, e=e, n=n, yaw=0, status=status, seconds=seconds)


def test_good_marks_pass():
    assert doubtful(ITEMS, [mark("a", 3), mark("b", 15), mark("c", 27), mark("d", None, None, 1, "cant_tell")]) == {}


def test_finds_untouched_copied_and_hasty_marks():
    bad = doubtful(ITEMS, [mark("a", 3), mark("b", 13), mark("c", 20.0, 0.0), mark("d", 35, seconds=2)])
    assert set(bad) == {2, 3, 4}  # counted from 1, as the page shows them

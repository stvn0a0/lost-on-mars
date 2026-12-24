import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from conftest import needs_data

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "marker"))
import build  # noqa: E402

ROOT_DATA = Path(__file__).resolve().parents[1] / "data"

from lostmars.flights import MARKED  # noqa: E402


@pytest.fixture
def fake_flight():
    t = np.arange(180.0)
    return SimpleNamespace(t=t, height=np.where((t < 12) | (t > 160), 1.0, 10.0))


def test_pick_is_evenly_spaced_in_time_and_above_4_m(fake_flight):
    i = build.pick(fake_flight, 8)
    assert len(set(i)) == 8 and (fake_flight.height[i] >= 4).all()
    gaps = np.diff(fake_flight.t[i])
    assert gaps.max() < 1.5 * gaps.min()


def test_plan_has_40_photos_and_10_repeats_far_apart():
    order = build.plan({f: list(range(8)) for f in MARKED}, repeats=10, seed=1)
    assert len(order) == 50 and len(set(order)) == 40
    spots = {}
    for at, item in enumerate(order):
        spots.setdefault(item, []).append(at)
    assert all(b - a >= 10 for a, b in (s for s in spots.values() if len(s) == 2))


def test_a_strip_uses_neighbors_from_the_same_stretch_only():
    log_e = np.array([0, 10, 20, 30, 40, 30, 20.0])  # out and back: 6 passes the same spot as 2, but later
    flight = SimpleNamespace(log_e=log_e, log_n=np.zeros(7), height=np.array([10, 10, 10, 10, 10, 10, 10.0]), photos=range(7))
    assert build.neighbors(flight, 2, reach_m=12) == [1, 2, 3]
    flight.height[1] = 2  # too low to be of use
    assert build.neighbors(flight, 2, reach_m=12) == [2, 3]


def test_a_strip_puts_every_photo_where_the_log_says(monkeypatch):
    # three photos 10 m apart going east, each with one bright dot at its center
    flat = np.zeros((build.TILE * build.SHARPER,) * 2)
    mid = len(flat) // 2
    flat[mid - 1 : mid + 1, mid - 1 : mid + 1] = 1
    monkeypatch.setattr(build, "flat_photo", lambda flight, j: (flat, np.ones_like(flat)))
    flight = SimpleNamespace(log_e=np.array([0, 10, 20.0]), log_n=np.zeros(3), height=np.full(3, 10.0), photos=range(3), sx=0.25, sy=0.25)
    picture, seen = build.strip(flight, 1)
    center, step = len(picture) // 2, int(10 / 0.25 * build.SHARPER)
    for x in (center - step, center, center + step):
        assert picture[center, x] > 0.5
    assert picture[center, center + step // 2] < 0.1 and seen[center, center]


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    out = tmp_path_factory.mktemp("marker")
    build.build("open-2", out)
    return out


@needs_data
def test_open_batch(page):
    key = json.loads((page / "key-open-2.json").read_text())
    assert len(key) == 50 and len({tuple(v) for v in key.values()}) == 40
    assert {v[0] for v in key.values()} == set(MARKED)


@needs_data
def test_page_gives_nothing_away(page):
    html = (page / "mark-open-2.html").read_text(encoding="utf8")
    items = json.loads(re.search(r'<script id="items" type="application/json">(.*?)</script>', html, re.S)[1])
    assert len(items) == 50
    for x in items:
        assert set(x) == {"id", "e0", "n0", "sx", "sy", "strip_png", "map_png"}
    assert "flight" not in re.sub(r"<(script|style).*?</\1>", "", html, flags=re.S).lower()


@needs_data
def test_starting_points_are_shifted_differently_each_time(page):
    from lostmars.fetch import DATA
    from lostmars.track import load_flight

    html = (page / "mark-open-2.html").read_text(encoding="utf8")
    items = json.loads(re.search(r'<script id="items" type="application/json">(.*?)</script>', html, re.S)[1])
    key = json.loads((page / "key-open-2.json").read_text())
    flights = {f: load_flight(f, DATA) for f in MARKED}
    off = [np.hypot(x["e0"] - flights[f].path_e[i], x["n0"] - flights[f].path_n[i]) for x in items for f, i in [key[x["id"]]]]
    assert max(off) <= 30.5 and np.median(off) > 10
    assert len({(x["e0"], x["n0"]) for x in items}) == 50


@pytest.mark.skipif(not (ROOT_DATA / "11" / "map.npz").exists(), reason="needs the sealed flights")
def test_sealed_batch(tmp_path):
    from lostmars.fetch import DATA
    from lostmars.flights import SEALED
    from lostmars.track import load_flight

    build.build("sealed", tmp_path)
    key = json.loads((tmp_path / "key-sealed.json").read_text())
    counts = {f: sum(v[0] == f for v in key.values()) for f in SEALED}
    assert set(counts.values()) == {15} and len({tuple(v) for v in key.values()}) == 60
    flights = {f: load_flight(f, DATA, why="mark") for f in SEALED}
    assert all(flights[f].height[i] >= 4 for f, i in key.values())
    html = (tmp_path / "mark-sealed.html").read_text(encoding="utf8")
    items = json.loads(re.search(r'<script id="items" type="application/json">(.*?)</script>', html, re.S)[1])
    assert [x["id"] for x in items] == list(key) and all(set(x) == {"id", "e0", "n0", "sx", "sy", "strip_png", "map_png"} for x in items)

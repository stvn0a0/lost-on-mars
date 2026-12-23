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


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    out = tmp_path_factory.mktemp("marker")
    build.build("open", out)
    return out


@needs_data
def test_open_batch(page):
    key = json.loads((page / "key-open.json").read_text())
    assert len(key) == 50 and len({tuple(v) for v in key.values()}) == 40
    assert {v[0] for v in key.values()} == set(MARKED)


@needs_data
def test_page_gives_nothing_away(page):
    html = (page / "mark-open.html").read_text(encoding="utf8")
    items = json.loads(re.search(r'<script id="items" type="application/json">(.*?)</script>', html, re.S)[1])
    assert len(items) == 50
    for x in items:
        assert set(x) == {"id", "e0", "n0", "sx", "sy", "photo_png", "map_png"}
    assert "flight" not in re.sub(r"<(script|style).*?</\1>", "", html, flags=re.S).lower()


@needs_data
def test_starting_points_are_shifted_differently_each_time(page):
    from lostmars.fetch import DATA
    from lostmars.track import load_flight

    html = (page / "mark-open.html").read_text(encoding="utf8")
    items = json.loads(re.search(r'<script id="items" type="application/json">(.*?)</script>', html, re.S)[1])
    key = json.loads((page / "key-open.json").read_text())
    flights = {f: load_flight(f, DATA) for f in MARKED}
    off = [np.hypot(x["e0"] - flights[f].path_e[i], x["n0"] - flights[f].path_n[i]) for x in items for f, i in [key[x["id"]]]]
    assert max(off) <= 30.5 and np.median(off) > 10
    assert len({(x["e0"], x["n0"]) for x in items}) == 50

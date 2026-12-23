import functools

import numpy as np
import pytest
import torch
from conftest import needs_data

from lostmars.camera import DEV
from lostmars.fetch import DATA
from lostmars.gridfilter import GridFilter, new_ground, run_flight, vote_weight
from lostmars.lostcheck import LostCheck
from lostmars.track import load_flight


def bump_at(e, n, half=240, step=0.25):
    """A score window with one hill, e meters east and n north of its center."""
    m = (torch.arange(2 * half + 1, device=DEV) - half) * step
    nn, ee = torch.meshgrid(-m, m, indexing="ij")
    return 0.8 * torch.exp(-((ee - e) ** 2 + (nn - n) ** 2) / 18)


def vote(f, weight, e=20, n=0):
    f.vote(bump_at(e, n), (0, 0), weight, 0.25, 0.25)


def test_new_ground():
    assert new_ground(0, 15) == 0 and new_ground(40, 15) == 1 and 0 < new_ground(10, 15) < 1
    assert new_ground(5, 15) < new_ground(10, 15)


def test_a_quarter_of_new_ground_earns_a_full_vote():
    assert vote_weight(0) == 0 and vote_weight(0.125) == 0.5 and vote_weight(0.25) == vote_weight(1) == 1


def test_vote_pulls_the_belief_to_the_hill():
    f = GridFilter(start_m=30)
    for _ in range(3):
        vote(f, 1, 20, 12)
    assert abs(f.mean()[0] - 20) < 1 and abs(f.mean()[1] - 12) < 1


def test_repeats_of_one_photo_do_not_add_certainty():
    f, g = GridFilter(), GridFilter()
    vote(f, 1)
    vote(g, 1)
    for _ in range(10):
        vote(g, new_ground(0, 15))
    assert abs(f.spread() - g.spread()) < 0.1


def test_push_moves_the_belief():
    f = GridFilter()
    f.push(100, -40)
    assert abs(f.mean()[0] - 100) < 1 and abs(f.mean()[1] + 40) < 1


def test_push_past_the_edge_does_not_break():
    f = GridFilter()
    f.push(500, 0)
    assert np.isfinite(f.mean()).all() and np.isfinite(f.spread())


def test_moving_blurs():
    f = GridFilter()
    before = f.spread()
    for _ in range(20):
        f.move()
    assert f.spread() > before + 0.5


@functools.lru_cache
def flown(number):
    f = load_flight(number, DATA)
    return f, run_flight(f, judge=lambda *a: 1.0, check=LostCheck(0.8, 0.3, 99))


@needs_data
@pytest.mark.parametrize("number,limit", [(27, 3), (26, 12)])  # quick check: 1.3 and 8.8 m
def test_filter_is_no_worse_than_quick_check(number, limit):
    f, rows = flown(number)
    last = [r for r in rows if r.p is not None][-1]  # after that it only drifts down to land
    assert np.hypot(last.e - f.path_e[last.photo], last.n - f.path_n[last.photo]) < limit


@needs_data
def test_near_the_ground_is_not_sure():
    f, rows = flown(27)
    low = [r for r in rows if f.height[r.photo] < 4]
    assert low and all(r.answer == "NOT SURE" and r.p is None for r in low)


@needs_data
def test_full_votes_make_the_filter_surer():
    flight = load_flight(27, DATA)
    run = lambda **how: run_flight(flight, lambda *a: 0.5, LostCheck(2, -1, 0), last=25, **how)
    careful, bold = run(), run(full_votes=True)
    assert bold[-1].spread < careful[-1].spread
    assert [r.weight for r in bold] == [r.weight for r in careful]  # the check still weighs new ground

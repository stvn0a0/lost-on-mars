import pytest
import torch
from conftest import needs_data

from lostmars.camera import DEV
from lostmars.fetch import DATA
from lostmars.match import best_place, highpass, match_photo, scores
from lostmars.track import load_flight


@pytest.fixture(scope="module")
def random_map():
    g = torch.Generator().manual_seed(1)
    return (torch.rand(600, 800, generator=g) * 200).to(DEV)


def cut(m, x, y):
    return m[y - 72 : y + 72, x - 72 : x + 72]


def peak(s):
    i = int(s.argmax())
    half = s.shape[0] // 2
    return i % s.shape[1] - half, i // s.shape[1] - half


ONES = torch.ones(144, 144, device=DEV)


def test_finds_a_piece_cut_from_the_map(random_map):
    s = scores(cut(random_map, 300, 420), ONES, highpass(random_map), (310, 400), 60)
    assert peak(s) == (300 - 310, 420 - 400) and s.max() > 0.95


def test_window_over_the_map_edge(random_map):
    s = scores(cut(random_map, 80, 80), ONES, highpass(random_map), (5, 5), 240)
    assert s.shape == (481, 481) and torch.isfinite(s).all()
    assert peak(s) == (75, 75)


def test_window_far_outside_the_map(random_map):
    s = scores(cut(random_map, 80, 80), ONES, highpass(random_map), (-3000, 5), 60)
    assert s.shape == (121, 121) and torch.isfinite(s).all()


def share_within(number, meters):
    f = load_flight(number, DATA)
    hit = total = 0
    for i in range(0, len(f.photos), 2):
        if f.height[i] < 4:
            continue
        here = (f.log_e[i], f.log_n[i])
        e, n = best_place(f, here, match_photo(f, i, here, 60))
        hit += ((e - f.path_e[i]) ** 2 + (n - f.path_n[i]) ** 2) ** 0.5 < meters
        total += 1
    return hit / total


@needs_data
@pytest.mark.parametrize("flight,least", [(27, 0.90), (23, 0.80)])  # quick check: 0.94 and 0.86
def test_same_quality_as_quick_check(flight, least):
    assert share_within(flight, 5) >= least

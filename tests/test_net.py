import functools

import numpy as np
import torch
from conftest import needs_data

from lostmars.camera import DEV
from lostmars.fetch import DATA
from lostmars.net import MatchNet, Pairs, join, judge, make_pairs, map_pairs, patches, train
from lostmars.track import load_flight


def easy_pairs(n, seed=0, flights=(0, 1, 2, 3)):
    """Right: both pictures alike. Wrong: unrelated."""
    g = torch.Generator().manual_seed(seed)
    a = torch.nn.functional.interpolate(torch.randn(n, 1, 16, 16, generator=g), size=64, mode="bilinear")
    b = torch.nn.functional.interpolate(torch.randn(n, 1, 16, 16, generator=g), size=64, mode="bilinear")
    y = (torch.arange(n) % 2).float()
    same = a + 0.3 * torch.randn(n, 1, 64, 64, generator=g)
    x = torch.cat([a, torch.where(y[:, None, None, None] > 0, same, b), torch.ones(n, 1, 64, 64)], 1)
    f = torch.tensor(flights)[torch.arange(n) // 2 % len(flights)]
    return Pairs(x.to(DEV), y.to(DEV), f, torch.where(y > 0, 1.0, 50.0))


def test_size():
    n = sum(p.numel() for p in MatchNet().parameters())
    assert 50_000 <= n <= 200_000


def test_held_out_flight_never_reaches_training():
    net = train(easy_pairs(240, flights=(9, 10, 12)), held_out=12, epochs=1)
    assert net.flights_used == {9, 10}


def test_learns_an_easy_case():
    net = train(easy_pairs(800), held_out=-1, epochs=8)
    test = easy_pairs(200, seed=1)
    with torch.no_grad():
        right = (net(test.x) > 0).float() == test.y
    assert right.float().mean() > 0.95


@functools.lru_cache
def some_pairs():
    f = load_flight(27, DATA)
    return f, make_pairs(f, (f.path_e, f.path_n), every=15)


@needs_data
def test_wrong_places_are_really_wrong():
    _, p = some_pairs()
    y = p.y.cpu()
    assert (y == 1).sum() >= 5 and (y == 0).sum() >= 20
    assert (p.distance[y == 0] > 10).all() and (p.distance[y == 1] <= 5).all()
    assert (p.flight == 27).all() and p.x.shape[1:] == (3, 64, 64)


@needs_data
def test_patch_from_the_right_place_correlates():
    f, p = some_pairs()
    x, y = p.x.cpu(), p.y.cpu()
    alike = torch.tensor([np.corrcoef(a[0][a[2] > 0], a[1][a[2] > 0])[0, 1] for a in x.numpy().astype(float) for a in [torch.tensor(a)]])
    assert alike[y == 1].mean() > alike[y == 0].mean() + 0.1


@needs_data
def test_map_pairs_are_half_right():
    f, _ = some_pairs()
    p = map_pairs(f, 40, seed=3)
    assert p.x.shape == (40, 3, 64, 64) and p.y.sum() == 20 and (p.flight == 27).all()


@needs_data
def test_judge_gives_a_chance():
    f, _ = some_pairs()
    i = len(f.photos) // 2
    c = judge(MatchNet().to(DEV))(f, i, (f.path_e[i], f.path_n[i]))
    assert 0 <= c <= 1
    assert patches(f, i, (f.path_e[i] + 5000, f.path_n[i])).isfinite().all()  # off the map


def test_join():
    a = join([easy_pairs(4), easy_pairs(6)])
    assert len(a.y) == 10 and a.x.shape[0] == 10

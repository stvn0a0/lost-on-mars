import torch

from lostmars.signals import simple_signals


def two_bumps(high, low, apart_px=40):
    s = torch.full((241, 241), -0.2)
    s[120, 120], s[120, 120 + apart_px] = high, low
    return s


def test_margin_is_best_minus_second_best_place():
    assert abs(simple_signals(two_bumps(0.8, 0.5), 10, 1)["margin"] - 0.3) < 0.01


def test_a_neighbor_closer_than_5_m_is_the_same_place():
    assert abs(simple_signals(two_bumps(0.8, 0.7, apart_px=10), 10, 1)["margin"] - 1.0) < 0.01


def test_higher_always_means_more_trustworthy():
    tight, loose = simple_signals(two_bumps(0.8, 0.5), 10, 1), simple_signals(two_bumps(0.8, 0.5), 10, 9)
    assert tight["spread"] > loose["spread"] and abs(tight["match"] - 0.8) < 1e-6 and tight["height"] == 10

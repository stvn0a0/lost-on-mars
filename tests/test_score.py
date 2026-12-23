import numpy as np

from lostmars.gridfilter import Row
from lostmars.score import auc, block_ranges, check_metrics, counts, push_noticed, verdict


def rows(answers):
    return [Row(i, 0, 0, 1, 0.5, a, 60, 1) for i, a in enumerate(answers)]


def test_auc():
    assert auc([3, 2, 1, 0], [True, True, False, False]) == 1
    assert auc([1, 1, 1, 1], [True, True, False, False]) == 0.5


def test_only_flights_with_enough_of_both_count():
    assert counts([True] * 8 + [False] * 8) and not counts([True] * 50 + [False] * 7)


def test_check_metrics():
    m = check_metrics(rows(["NO", "NO", "NOT SURE", "YES", "NO"]), [1, 2, 3, 20, 20], 10)
    assert m["no_when_fine"] == 2 / 3 and m["sure_and_wrong"] == 1 / 3


def test_photos_near_the_ground_are_not_scored():
    r = rows(["NO", "NOT SURE"])
    r[1].p = None
    assert check_metrics(r, [1, 1], 10)["no_when_fine"] == 1


def test_verdict_lines():
    assert verdict(0.80, 0.75, 0.60, 0.05, 0.80) == {"network": True, "check": True, "may_continue": True}
    assert not verdict(0.84, 0.80, 0.60, 0.05, 0.80)["network"]  # only 0.04 better
    assert not verdict(0.90, 0.60, 0.60, 0.06, 0.80)["check"]
    assert verdict(0.60, 0.60, 0.60, 0.15, 0.50)["may_continue"]
    assert not verdict(0.90, 0.60, 0.60, 0.16, 0.90)["may_continue"]


def test_always_no_and_always_yes_both_fail():
    assert not verdict(0.90, 0.60, 1.0, 0.02, 0.0)["may_continue"]
    assert not verdict(0.90, 0.60, 0.0, 0.0, 1.0)["may_continue"]


def test_push_noticed_within_10_photos():
    no9 = ["NO"] * 9
    assert push_noticed(rows(no9 + ["YES"]), 0) and not push_noticed(rows(no9 + ["NO", "YES"]), 0)
    assert not push_noticed(rows(["YES"] + no9 + ["NO"]), 1)


def test_range_covers_the_value_and_grows_with_disagreement():
    mean = lambda parts: float(np.mean(np.concatenate(parts)))
    alike = {f: np.random.default_rng(f).normal(0.5, 0.1, 80) for f in range(6)}
    apart = {f: v + f * 0.2 for f, v in alike.items()}
    a, b = block_ranges(mean, alike), block_ranges(mean, apart)
    assert a[0] < 0.5 < a[1] and b[1] - b[0] > 3 * (a[1] - a[0])

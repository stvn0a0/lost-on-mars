import numpy as np
import pytest

from lostmars.flights import OPEN
from lostmars.run_step2 import Trace, choose_thresholds, flights_used_for_thresholds, main, push_plan, ranker
from lostmars.truth import MissingMarks


def test_refuses_without_marks(tmp_path):
    with pytest.raises(MissingMarks):
        main(["--round", "1", "--data", str(tmp_path)])


def test_refuses_a_third_round():
    with pytest.raises(SystemExit):
        main(["--round", "3"])


def test_thresholds_never_see_the_scored_flight():
    assert flights_used_for_thresholds(held_out=25) == set(OPEN) - {25}


def test_pushes_are_100_m_fixed_and_in_the_air():
    height = np.r_[np.ones(10), np.full(160, 10.0), np.ones(10)]
    a, b = push_plan(height, flight=9), push_plan(height, flight=9)
    assert a == b and len(a) == 20 and len({at for at, _, _ in a}) == 20
    for at, de, dn in a:
        assert abs(np.hypot(de, dn) - 100) < 1e-6 and 10 < at < 160
    assert push_plan(height, flight=10) != a


def test_ranker_turns_a_signal_into_0_to_1():
    r = ranker([1, 2, 3, 4])
    assert r(0) == 0 and r(9) == 1 and r(2.5) == 0.5


def trace(p, spread, err):
    n = len(p)
    return Trace(np.array(p, float), np.array(spread, float), np.ones(n), np.array(err, float))


def test_thresholds_separate_an_easy_case():
    fine, lost = trace([0.9] * 60, [1] * 60, [1] * 60), trace([0.1] * 20, [1] * 20, [50] * 20)
    pushes = [trace([0.1] * 12, [1] * 12, [100] * 12) for _ in range(5)]
    c = choose_thresholds([(fine, pushes), (lost, pushes)], lost_m=10)
    assert 0.1 < c.no_at < 0.9 and c.yes_at < c.no_at


def test_thresholds_never_settle_for_never_saying_no():
    rng = np.random.default_rng(0)
    p = rng.random(200)
    muddle = trace(p, np.ones(200), np.where(rng.random(200) < 0.3, 50, 1))
    c = choose_thresholds([(muddle, [trace([0.5] * 12, [1] * 12, [100] * 12)])], lost_m=10)
    assert c.no_at < 0.9

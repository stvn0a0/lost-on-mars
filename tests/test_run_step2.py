import functools

import numpy as np
import pytest
import torch
from conftest import needs_data

from lostmars.fetch import DATA
from lostmars.flights import OPEN
from lostmars.gridfilter import Seen, run_flight
from lostmars.lostcheck import LostCheck
from lostmars.run_step2 import (
    Trace, as_trace, believed_signals, check_gap, choose_thresholds, claim_cache, flights_used_for_thresholds, main,
    push_averages, push_plan, ranker, run_pushes, trace_flight,
)
from lostmars.track import load_flight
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


def test_thresholds_prefer_a_setting_that_meets_both_limits():
    """0% wrong NOs with half the fine photos beats more NOs that are sometimes wrong."""
    err = [1] * 100 + [50] * 10
    p = [0.9] * 50 + [0.5] * 50 + [0.5] * 10
    base = trace(p, [1] * 110, err)
    c = choose_thresholds([(base, [trace([0.02] * 12, [1] * 12, [100] * 12)])], lost_m=10)
    assert c.no_at > 0.5


@functools.lru_cache
def pushed_flight():
    """Flight 27 with a made-up judge and the log as truth, so no real score is computed."""
    f = load_flight(27, DATA)
    ask = lambda flight, i, at: min(1.0, float(np.hypot(at[0] - flight.log_e[i], at[1] - flight.log_n[i])) / 200)
    return f, ask, trace_flight(f, ask, (f.log_e, f.log_n))


@needs_data
def test_each_push_keeps_its_own_numbers():
    _, _, (base, pushed) = pushed_flight()
    for d in [base, *pushed]:
        assert np.allclose(d["network"], np.minimum(1, np.array(d["err"]) / 200), atol=1e-6)


@needs_data
def test_thresholds_see_the_same_averages_as_the_real_run():
    f, ask, (base, pushed) = pushed_flight()
    planned = push_averages(as_trace(base, "network", float), [as_trace(d, "network", float) for d in pushed])
    snapshots = {at: None for at, _, _ in push_plan(f.height, 27)}
    decide = lambda flight, i, at, seen: ask(flight, i, at)
    run_flight(f, decide, LostCheck(2, -1, 0), snapshots=snapshots)
    for mine, (_, _, check) in zip(planned, run_pushes(f, decide, snapshots, 10), strict=True):
        assert abs(mine[-1] - check.average) < 1e-6


@needs_data
def test_a_push_does_not_make_the_next_photo_all_new():
    _, _, (base, pushed) = pushed_flight()
    assert np.median([d["weight"][0] for d in pushed]) < 0.6


def test_old_results_are_never_mixed_with_new_marks(tmp_path):
    a, b = tmp_path / "marks.json", tmp_path / "round1"
    a.write_text("one")
    claim_cache(b, [a])
    claim_cache(b, [a])
    a.write_text("two")
    with pytest.raises(SystemExit, match="round1"):
        claim_cache(b, [a])


def test_rough_marks_stop_the_run():
    check_gap(1.9, remarked=False)
    check_gap(2.6, remarked=True)
    with pytest.raises(SystemExit):
        check_gap(2.6, remarked=False)
    with pytest.raises(SystemExit):
        check_gap(float("nan"), remarked=True)


def test_simple_match_signal_may_slide_3_m_like_the_network():
    s = torch.zeros(241, 241)
    s[120, 131] = 0.9  # 2.75 m east of the believed place
    axis = (np.arange(241) - 120) * 0.25
    seen = Seen(s, axis, -axis, 1.0)
    assert believed_signals(seen, 10, (0.0, 0.0))["match"] == pytest.approx(0.9)

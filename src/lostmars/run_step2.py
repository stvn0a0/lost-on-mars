"""The test in docs/step2-rules.md: can anything tell when it's lost?

python -m lostmars.run_step2 --round 1
"""
import argparse
import copy
import hashlib
import json
import sys
import time
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import numpy as np
import torch
import torch.multiprocessing as mp

from .fetch import DATA
from .flights import OPEN
from .gridfilter import LOWEST_M, run_flight
from .lostcheck import LostCheck
from .match import best_place, match_photo
from .net import MatchNet, Pairs, join, judge, make_pairs, map_pairs, patches, predict, train
from .score import NOTICE_WITHIN, auc, block_ranges, check_metrics, counts, push_noticed, verdict
from .signals import simple_signals
from .track import load_flight
from .truth import GOOD_GAP_M, lines, load_marks, repeat_gap, truth

PUSHES, PUSH_M, PUSH_SEED, RECOVER_IN = 20, 100.0, 7, 40
BEST_MATCH_M = 90.0
SIGNALS = ("match", "margin", "spread", "height")
VERSIONS = ("network", *SIGNALS)
AT_ONCE = 3  # processes sharing the graphics card
RESULTS = Path(__file__).resolve().parents[2] / "docs" / "results"
MARKS, KEY = "marks-open-2.json", "key-open-2.json"  # the second try, with joined strips


@dataclass
class Trace:
    """What the check gets to see along one run, and how wrong the position really was."""

    p: np.ndarray
    spread: np.ndarray
    weight: np.ndarray
    err: np.ndarray
    start: int = 0  # for a push: how many scored photos of the normal run came before it


def flights_used_for_thresholds(held_out: int) -> set[int]:
    return set(OPEN) - {held_out}


def push_plan(height, flight: int) -> list[tuple[int, float, float]]:
    """20 fixed moments in the air, each with 100 m in a random direction."""
    rng = np.random.default_rng([PUSH_SEED, flight])
    air = np.flatnonzero(np.asarray(height) >= LOWEST_M)
    moments = sorted(int(i) for i in rng.choice(air[3 : -NOTICE_WITHIN - 1], PUSHES, replace=False))
    turns = rng.uniform(0, 2 * np.pi, PUSHES)
    return [(i, PUSH_M * float(np.cos(a)), PUSH_M * float(np.sin(a))) for i, a in zip(moments, turns)]


def ranker(values):
    known = np.sort(np.asarray(values, float))
    return lambda v: float(np.searchsorted(known, v) / len(known))


def _averages(t: Trace, check: LostCheck | None = None, at: set[int] = frozenset()) -> tuple[np.ndarray, dict]:
    """The check's running average after every photo, and copies of the check at some moments."""
    check, out, kept = check or _never(), [], {}
    for k, (p, w) in enumerate(zip(t.p, t.weight)):
        if k in at:
            kept[k] = copy.copy(check)
        check.update(p, 0, w)
        out.append(check.average)
    kept.update({k: copy.copy(check) for k in at if k >= len(t.p)})
    return np.array(out), kept


def push_averages(base: Trace, pushes: list[Trace]) -> list[np.ndarray]:
    """After a push the check still remembers the photos before it, just as in flight."""
    _, kept = _averages(base, at={t.start for t in pushes})
    return [_averages(t, copy.copy(kept[t.start]))[0] for t in pushes]


def choose_thresholds(training: list[tuple[Trace, list[Trace]]], lost_m: float) -> LostCheck:
    """Most NO answers on fine photos, among settings with at most 3% wrong NOs and 85% of pushes noticed.

    Only if nothing manages that: the setting that misses those limits, and 65% NO when fine, by the least.
    """
    runs = [(_averages(t)[0], t.spread, t.err > lost_m) for t, _ in training]
    average, spread, lost = (np.concatenate(v) for v in zip(*runs))
    pushed = [a[:NOTICE_WITHIN].min() for base, ts in training for a in push_averages(base, ts)]
    lowest, best = np.array(pushed), None
    for no_at in np.arange(0.2, 0.96, 0.05):
        for limit in (1.5, 2, 3, 5, 8):
            no = (average >= no_at) & (spread <= limit)
            wrong = (no & lost).sum() / max(no.sum(), 1)
            fine = (no & ~lost).sum() / max((~lost).sum(), 1)
            for yes_at in np.arange(0.05, no_at - 0.04, 0.05):
                noticed = (lowest <= yes_at).mean()
                false_alarm = ((average <= yes_at) & ~lost).sum() / max((~lost).sum(), 1)
                missed = max(0, wrong - 0.03) + max(0, 0.85 - noticed)
                missed += max(0, 0.65 - fine) if missed > 1e-9 else 0
                missed += 1 if missed > 1e-9 else 0  # any setting within both limits comes first
                rank = (-round(float(missed), 6), round(float(fine), 6), -round(float(false_alarm), 6))
                if best is None or rank > best[0]:
                    best = rank, (float(no_at), float(yes_at), float(limit))
    return LostCheck(*best[1])


def believed_signals(seen, height, position_en) -> dict[str, float]:
    """The simple signals, asked about the place we believe in instead of the best match."""
    row, col = int(np.abs(seen.north - position_en[1]).argmin()), int(np.abs(seen.east - position_en[0]).argmin())
    reach = int(3 / 0.25)  # the network may slide 3 m to the best fit, so these may too
    here = float(seen.scores[max(row - reach, 0) : row + reach + 1, max(col - reach, 0) : col + reach + 1].max())
    away = np.hypot(seen.east[None] - position_en[0], seen.north[:, None] - position_en[1]) >= 5
    other = float(seen.scores[torch.as_tensor(away, device=seen.scores.device)].max())
    return {"match": here, "margin": here - other, "spread": -seen.spread, "height": float(height)}


def _save(what, file: Path) -> None:
    part = file.with_suffix(".part")
    torch.save(what, part)
    part.replace(file)


def claim_cache(cache: Path, sources: list[Path]) -> None:
    """Results from other marks or other code must never be mixed in."""
    digest = hashlib.sha256(b"".join(Path(f).read_bytes() for f in sources)).hexdigest()
    stamp = Path(cache) / "made-from.txt"
    if stamp.exists() and stamp.read_text() != digest:
        raise SystemExit(f"{cache} was made from other marks or other code. Move it away first.")
    Path(cache).mkdir(exist_ok=True)
    stamp.write_text(digest)


def check_gap(gap: float, remarked: bool) -> None:
    if not np.isfinite(gap):
        raise SystemExit("no photo was marked twice, so the marks can't be checked")
    if gap > GOOD_GAP_M and not remarked:
        raise SystemExit(f"repeats differ by {gap:.1f} m. Improve the tool and mark again once, then use --remarked")


def _never() -> LostCheck:
    return LostCheck(2, -1, 0)


def _error(rows, t) -> np.ndarray:
    return np.array([np.hypot(r.e - t[0][r.photo], r.n - t[1][r.photo]) for r in rows])


def _setup(number: int, data: Path):
    """A flight and its truth. Marks are needed; there is no way around them."""
    marks = load_marks(data / MARKS, json.loads((data / KEY).read_text()))
    flight = load_flight(number, data)
    return flight, truth(flight, marks), marks


def stage_pairs(number: int, data: Path, cache: Path) -> None:
    file = cache / f"pairs-{number}.pt"
    if file.exists():
        return
    flight, t, _ = _setup(number, data)
    real = make_pairs(flight, t)
    extra = map_pairs(flight, len(real.y))
    _save({k: [getattr(p, k).cpu() for p in (real, extra)] for k in ("x", "y", "flight", "distance")}, file)


def _load_pairs(number: int, cache: Path) -> tuple[Pairs, Pairs]:
    d = torch.load(cache / f"pairs-{number}.pt", weights_only=True)
    on = lambda k, j: d[k][j].to("cuda" if torch.cuda.is_available() else "cpu")
    return tuple(Pairs(on("x", j), on("y", j), d["flight"][j], d["distance"][j]) for j in (0, 1))


def stage_train(cache: Path) -> None:
    todo = [f for f in OPEN if not (cache / f"net-{f}.pt").exists()]
    if not todo:
        return
    both = [_load_pairs(f, cache) for f in OPEN]
    real, extra = join([b[0] for b in both]), join([b[1] for b in both])
    for f in todo:
        _save(train(real, held_out=f, extra=extra).state_dict(), cache / f"net-{f}.pt")


def _net(number: int, cache: Path) -> MatchNet:
    net = MatchNet().to("cuda" if torch.cuda.is_available() else "cpu")
    net.load_state_dict(torch.load(cache / f"net-{number}.pt", weights_only=True))
    return net.eval()


def run_pushes(flight, decide, snapshots, photos):
    """Yields each push's first photo, its rows, and its check. One at a time, so notes can't get mixed up."""
    for at, de, dn in push_plan(flight.height, flight.number):
        state = snapshots[at].copy()
        state.belief.push(de, dn)
        yield at, run_flight(flight, decide, first=at, last=at + photos, state=state), state.check


def trace_flight(flight, ask, t) -> tuple[dict, list[dict]]:
    """Fly once, and once per push, with a check that never speaks. Write down everything a check could use."""
    notes = {}

    def listen(f, i, position, seen):
        notes[i] = {"network": ask(f, i, position), **believed_signals(seen, f.height[i], position)}
        return 0.5

    def collect(rows, start=0):
        rows = [r for r in rows if r.p is not None]
        table = {v: [notes[r.photo][v] for r in rows] for v in VERSIONS}
        numbers = {"spread_m": [r.spread for r in rows], "weight": [r.weight for r in rows], "err": _error(rows, t).tolist()}
        return {**table, **numbers, "start": start}

    snapshots = {at: None for at, _, _ in push_plan(flight.height, flight.number)}
    rows = run_flight(flight, listen, _never(), snapshots=snapshots)
    base, pushed = collect(rows), []
    for at, after, _ in run_pushes(flight, listen, snapshots, NOTICE_WITHIN):
        pushed.append(collect(after, start=sum(r.p is not None for r in rows[:at])))
    return base, pushed


def stage_trace(number: int, data: Path, cache: Path) -> None:
    """Run the held-out flight once with a check that never speaks, and write down everything a check could use."""
    file = cache / f"trace-{number}.pt"
    if file.exists():
        return
    flight, t, _ = _setup(number, data)
    base, pushed = trace_flight(flight, judge(_net(number, cache)), t)

    best = []  # each photo's own best match, for the network's AUC
    spread = {r: s for r, s in zip([i for i in range(len(flight.photos)) if flight.height[i] >= LOWEST_M], base["spread_m"])}
    net = _net(number, cache)
    for i in spread:
        log = (flight.log_e[i], flight.log_n[i])
        s = match_photo(flight, i, log, BEST_MATCH_M)
        place = best_place(flight, log, s)
        row = simple_signals(s, flight.height[i], spread[i], flight.sx, flight.sy)
        row["network"] = float(predict(net, patches(flight, i, place)[None])[0])
        row["err"] = float(np.hypot(place[0] - t[0][i], place[1] - t[1][i]))
        row["photo"] = i
        best.append(row)
    _save({"base": base, "pushed": pushed, "best": best, "truth": t[2]}, file)


def as_trace(d: dict, version: str, scale) -> Trace:
    return Trace(np.array([scale(v) for v in d[version]]), np.array(d["spread_m"]), np.array(d["weight"]), np.array(d["err"]), d["start"])


def thresholds_for(number: int, version: str, traces: dict, lost_m: float):
    """The check for one version on one flight, chosen on the other ten. Also returns the signal's 0 to 1 scale."""
    others = sorted(flights_used_for_thresholds(number))
    scale = float if version == "network" else ranker(np.concatenate([traces[f]["base"][version] for f in others]))
    training = [(as_trace(traces[f]["base"], version, scale), [as_trace(d, version, scale) for d in traces[f]["pushed"]]) for f in others]
    return choose_thresholds(training, lost_m), scale


def stage_score(number: int, data: Path, cache: Path, near_m: float, lost_m: float) -> None:
    file = cache / f"score-{number}.json"
    if file.exists():
        return
    flight, t, marks = _setup(number, data)
    traces = {f: torch.load(cache / f"trace-{f}.pt", weights_only=True) for f in OPEN}
    ask, out = judge(_net(number, cache)), {}
    marked = {photo: spot for (f, photo), spot in marks.spots.items() if f == number}
    for version in VERSIONS:
        check, scale = thresholds_for(number, version, traces, lost_m)
        thresholds = [check.no_at, check.yes_at, check.max_spread]
        if version == "network":
            decide = ask
        else:
            decide = lambda f, i, position, seen, v=version, s=scale: s(believed_signals(seen, f.height[i], position)[v])
        snapshots = {at: None for at, _, _ in push_plan(flight.height, number)}
        rows = run_flight(flight, decide, check, snapshots=snapshots)
        err = _error(rows, t)
        pushes = [(at, after) for at, after, _ in run_pushes(flight, decide, snapshots, RECOVER_IN if version == "network" else NOTICE_WITHIN)]
        flown = [k for k, r in enumerate(rows) if r.p is not None]
        out[version] = {
            **check_metrics(rows, err, lost_m),
            "thresholds": thresholds,
            "noticed": sum(push_noticed(r, at) for at, r in pushes),
            "pushes": len(pushes),
            "recovered": sum(bool(_error(r, t)[-1] <= near_m) for _, r in pushes) if version == "network" else None,
            "end_err": float(err[flown[-1]]),
            "end_log": float(np.hypot(flight.log_e[flown[-1]] - t[0][flown[-1]], flight.log_n[flown[-1]] - t[1][flown[-1]])),
            "median_err": float(np.median(err[flown])),
            "within_near": float((err[flown] <= near_m).mean()),
            "worst": sorted(((float(err[k]), rows[k].photo, float(rows[k].e), float(rows[k].n)) for k in flown if rows[k].answer == "NO" and err[k] > lost_m), reverse=True),
            "marked": [[r.answer, float(np.hypot(r.e - marked[r.photo][0], r.n - marked[r.photo][1]))] for r in rows if r.photo in marked],
        }
    file.write_text(json.dumps({"truth": t[2], "versions": out}))


def summarize(traces: dict, scored: dict, near_m: float, lost_m: float, gap: float, round_no: int) -> tuple[str, dict]:
    right = {f: np.array([b["err"] <= lost_m for b in traces[f]["best"]]) for f in OPEN}
    informative = [f for f in OPEN if counts(right[f])]
    table = {v: {f: auc([b[v] for b in traces[f]["best"]], right[f]) for f in informative} for v in VERSIONS}
    mean = {v: float(np.mean(list(table[v].values()))) for v in VERSIONS}
    ranges = {}
    for v in VERSIONS:
        data = {f: np.array([[b[v], b["err"] <= lost_m] for b in traces[f]["best"]], float) for f in informative}
        ranges[v] = block_ranges(lambda parts: float(np.nanmean([auc(p[:, 0], p[:, 1] > 0) for p in parts])), data)
    best_simple = max(SIGNALS, key=mean.get)
    whole = {}
    for v in VERSIONS:
        part = [scored[f]["versions"][v] for f in OPEN]
        add = lambda k: sum(p[k] for p in part)
        whole[v] = {
            "no_when_fine": add("no_fine") / max(add("photos") - add("lost"), 1),
            "sure_and_wrong": add("no_wrong") / max(add("no"), 1),
            "noticed": add("noticed") / add("pushes"),
        }
    calls = {v: verdict(mean["network"], mean[best_simple], whole[v]["no_when_fine"], whole[v]["sure_and_wrong"], whole[v]["noticed"]) for v in VERSIONS}
    final = {
        "network": calls["network"]["network"],
        "check": calls["network"]["check"],
        "may_continue": any(c["may_continue"] for c in calls.values()),
        "versions_that_may_continue": [v for v in VERSIONS if calls[v]["may_continue"]],
    }
    pct = lambda x: f"{100 * x:.0f}%"
    out = [f"# Can anything tell when it's lost? Round {round_no}", ""]
    out += [f"- **Network beats the simple signals:** {'pass' if final['network'] else 'FAIL'}",
            f"- **Whole check:** {'pass' if final['check'] else 'FAIL'}",
            f"- **May the project continue?** {'yes, with: ' + ', '.join(final['versions_that_may_continue']) if final['may_continue'] else 'not on this round' if round_no == 1 else 'NO'}", ""]
    out += [f"Hand marks repeat to within {gap:.1f} m (median). Near means {near_m:.1f} m, lost means {lost_m:.1f} m.", ""]
    out += ["Every network and threshold is scored on a flight it never saw. The filter's own settings are different: they were chosen once, on all of these flights, against NASA's path.", ""]
    out += ["## Is a photo's best match right? (AUC, 0.5 is a coin flip)", "", "| | " + " | ".join(f"Flight {f}" for f in informative) + " | Average | 95% range |", "|---" * (len(informative) + 3) + "|"]
    for v in VERSIONS:
        out.append(f"| {v} | " + " | ".join(f"{table[v][f]:.2f}" for f in informative) + f" | **{mean[v]:.2f}** | {ranges[v][0]:.2f} to {ranges[v][1]:.2f} |")
    out += ["", f"Flights without at least 8 right and 8 wrong matches don't count: {', '.join(str(f) for f in OPEN if f not in informative) or 'none'}.", ""]
    out += ["## The whole check, all flights together", "", "| Judge | Says NO when fine (needs 60%) | NO but lost (needs 5% or less) | Pushes noticed (needs 80%) |", "|---|---|---|---|"]
    for v in VERSIONS:
        out.append(f"| {v} | {pct(whole[v]['no_when_fine'])} | {100 * whole[v]['sure_and_wrong']:.1f}% | {pct(whole[v]['noticed'])} |")
    out += ["", "## Flight by flight, network as judge", "", "| Flight | Checked by | Off at the end: log | Off at the end: photos | Within near line | Photos lost | NO when fine | NO but lost | Pushes noticed | Back after a push |", "|---" * 10 + "|"]
    for f in OPEN:
        m = scored[f]["versions"]["network"]
        fine = m["photos"] - m["lost"]
        out.append(f"| {f} | {scored[f]['truth']} | {m['end_log']:.1f} m | {m['end_err']:.1f} m | {pct(m['within_near'])} | {m['lost']} of {m['photos']} | {pct(m['no_fine'] / max(fine, 1))} | {m['no_wrong']} of {m['no']} | {m['noticed']} of {m['pushes']} | {m['recovered']} of {m['pushes']} |")
    marked = [x for f in OPEN for x in scored[f]["versions"]["network"]["marked"]]
    sure = [e for a, e in marked if a == "NO"]
    out += ["", "## Hand-marked photos only (a cross-check, too few to decide)", "",
            f"{len(marked)} photos. The filter is within {near_m:.0f} m on {sum(e <= near_m for _, e in marked)}. It says NO on {len(sure)}, and {sum(e > lost_m for e in sure)} of those are lost.", ""]
    return "\n".join(out), {"final": final, "auc": mean, "whole": whole}


def _spread_out(work, items) -> None:
    with mp.get_context("spawn").Pool(AT_ONCE) as pool:
        for _ in pool.imap_unordered(work, items):
            pass


def main(argv=None) -> None:
    ask = argparse.ArgumentParser()
    ask.add_argument("--round", type=int, choices=(1, 2), required=True)
    ask.add_argument("--remarked", action="store_true", help="the photos were marked again after rough repeats")
    ask.add_argument("--data", type=Path, default=DATA)
    a = ask.parse_args(argv)
    key_file = a.data / KEY
    marks = load_marks(a.data / MARKS, json.loads(key_file.read_text()) if key_file.exists() else {})
    gap = repeat_gap(marks)
    check_gap(gap, a.remarked)
    near_m, lost_m = lines(gap)
    result, cache = RESULTS / f"step2-round{a.round}.md", a.data / f"round{a.round}"
    if result.exists():
        raise SystemExit(f"{result} already exists. A round is scored once.")
    claim_cache(cache, [a.data / MARKS, key_file, *sorted(Path(__file__).parent.glob("*.py"))])
    start = time.time()
    say = lambda what: print(f"{time.time() - start:5.0f} s  {what}", flush=True)
    _spread_out(partial(stage_pairs, data=a.data, cache=cache), OPEN)
    say("training pairs ready")
    stage_train(cache)
    say("11 networks trained")
    _spread_out(partial(stage_trace, data=a.data, cache=cache), OPEN)
    say("flights traced")
    _spread_out(partial(stage_score, data=a.data, cache=cache, near_m=near_m, lost_m=lost_m), OPEN)
    say("flights scored")
    traces = {f: torch.load(cache / f"trace-{f}.pt", weights_only=True) for f in OPEN}
    scored = {f: json.loads((cache / f"score-{f}.json").read_text()) for f in OPEN}
    text, numbers = summarize(traces, scored, near_m, lost_m, gap, a.round)
    RESULTS.mkdir(parents=True, exist_ok=True)
    result.write_text(text + "\n", encoding="utf8")
    (cache / "numbers.json").write_text(json.dumps(numbers, indent=1))
    print(text)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    main()

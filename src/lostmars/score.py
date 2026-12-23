"""Scores, their error ranges, and the pass lines from docs/step2-rules.md."""
import numpy as np

ENOUGH = 8
NOTICE_WITHIN = 10


def auc(values, right) -> float:
    """Chance that a right photo gets a higher value than a wrong one. 0.5 is a coin flip."""
    values, right = np.asarray(values, float), np.asarray(right, bool)
    a, b = values[right], values[~right]
    if len(a) == 0 or len(b) == 0:
        return float("nan")
    return float((a[:, None] > b[None]).mean() + 0.5 * (a[:, None] == b[None]).mean())


def counts(right) -> bool:
    right = np.asarray(right, bool)
    return bool(right.sum() >= ENOUGH and (~right).sum() >= ENOUGH)


def check_metrics(rows, err, lost_m: float) -> dict:
    use = np.array([r.p is not None for r in rows], bool)
    no = np.array([r.answer == "NO" for r in rows], bool)[use]
    lost = np.asarray(err, float)[use] > lost_m
    share = lambda part, whole: float(part.sum() / whole.sum()) if whole.sum() else 0.0
    return {
        "no_when_fine": share(no & ~lost, ~lost),
        "sure_and_wrong": share(no & lost, no),
        "photos": int(use.sum()),
        "lost": int(lost.sum()),
        "no": int(no.sum()),
        "no_wrong": int((no & lost).sum()),
        "no_fine": int((no & ~lost).sum()),
    }


def push_noticed(rows, pushed_at: int) -> bool:
    return any(r.answer == "YES" for r in rows if pushed_at <= r.photo < pushed_at + NOTICE_WITHIN)


def block_ranges(metric, per_flight: dict, block: int = 8, n: int = 500, seed: int = 0) -> tuple[float, float]:
    """95% range. Neighboring photos aren't independent, so resample whole flights, then blocks of photos.

    metric gets a list of arrays, one per drawn flight.
    """
    rng, names, found = np.random.default_rng(seed), list(per_flight), []
    for _ in range(n):
        parts = []
        for name in rng.choice(len(names), len(names)):
            data = per_flight[names[name]]
            starts = rng.integers(0, len(data), max(1, round(len(data) / block)))
            parts.append(data[(starts[:, None] + np.arange(block)).ravel() % len(data)])
        found.append(metric(parts))
    low, high = np.nanpercentile(found, [2.5, 97.5])
    return float(low), float(high)


def verdict(net_auc, best_simple_auc, no_when_fine, sure_and_wrong, pushes_noticed) -> dict[str, bool]:
    at_least = lambda a, b: a >= b - 1e-9
    return {
        "network": bool(at_least(net_auc, 0.80) and at_least(net_auc - best_simple_auc, 0.05)),
        "check": bool(at_least(0.05, sure_and_wrong) and at_least(no_when_fine, 0.60) and at_least(pushes_noticed, 0.80)),
        "may_continue": bool(at_least(0.15, sure_and_wrong) and at_least(no_when_fine, 0.60) and at_least(pushes_noticed, 0.50)),
    }

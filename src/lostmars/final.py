"""The final test on the sealed flights. The rules are in docs/final-rules.md.

python -m lostmars.final --freeze      before the tag: train the final network, choose the plain score's limits
python -m lostmars.final --practice    the whole thing on flights 9 and 27, each with a network that never saw it
python -m lostmars.final               the real run, once
python -m lostmars.final --browser     afterward: compare with the version on the web page
"""
import argparse
import hashlib
import json
import subprocess
import sys
import time
from functools import partial
from pathlib import Path

import numpy as np
import torch

from .fetch import DATA
from .flights import OPEN, SEALED
from .gridfilter import SEARCH_M, run_flight
from .lostcheck import LostCheck
from .match import best_place, match_photo
from .net import join, judge, train
from .pack import pack_flight, read_weights, unseen_net, write_weights
from .reference import MAX_SPREAD, NO_AT, YES_AT, packed_flight, write_expected
from .run_step2 import BEST_MATCH_M, RECOVER_IN, RESULTS, _load_pairs, _spread_out, as_trace, believed_signals, choose_thresholds, push_plan, ranker, run_pushes
from .score import block_ranges, push_noticed
from .truth import LOST_M, NEAR_M, Marks, load_marks

REPO = Path(__file__).resolve().parents[2]
FROZEN = Path(__file__).resolve().parent / "frozen"
MARKS, KEY = "marks-sealed.json", "key-sealed.json"
PRACTICE = (9, 27)
PRACTICE_MARKS, PRACTICE_KEY = "marks-open-2.json", "key-open-2.json"
STARTED = "final-started.txt"
BLOCK = 3  # marked photos, or pushes, drawn together
METHODS = {"log": "the log alone", "alone": "each photo alone", "full": "the filter with full votes", "program": "the program"}
JUDGES = {"network": ("network", "program"), "match": ("plain match score", "match_err")}


def _git(repo: Path, *what: str) -> str:
    return subprocess.run(["git", *what], cwd=repo, capture_output=True, text=True).stdout.strip()


def check_ready(repo: Path, data: Path, result: Path, crash: str | None) -> Marks:
    """Every reason not to run. Only a crash, told in the result, allows newer code or a second start."""
    if result.exists():
        raise SystemExit(f"{result} exists. The final test runs once.")
    if _git(repo, "status", "--porcelain"):
        raise SystemExit("some files are changed and not committed")
    tagged = _git(repo, "rev-parse", "--verify", "--quiet", "refs/tags/final^{commit}")
    if not tagged:
        raise SystemExit("the tag `final` doesn't exist yet")
    starts = _starts(data)
    if crash and not starts:
        raise SystemExit("--after-crash makes no sense: the final test was never started")
    if tagged != _git(repo, "rev-parse", "HEAD") and not crash:
        raise SystemExit("the code isn't the code under the tag `final`")
    if starts and not crash:
        raise SystemExit("the final test was started before. If it crashed, say what broke with --after-crash")
    if starts and starts[0]["marks"] != _fingerprint(data):
        raise SystemExit("the marks aren't the ones the first start used")
    return load_marks(data / MARKS, json.loads((data / KEY).read_text()))


def _fingerprint(data: Path) -> str:
    return hashlib.sha256((data / MARKS).read_bytes() + (data / KEY).read_bytes()).hexdigest() if (data / MARKS).exists() else ""


def _starts(data: Path) -> list[dict]:
    file = data / STARTED
    return [json.loads(line) for line in file.read_text(encoding="utf8").splitlines()] if file.exists() else []


def note_start(repo: Path, data: Path, crash: str | None) -> None:
    note = dict(time=time.strftime("%Y-%m-%d %H:%M:%S"), commit=_git(repo, "rev-parse", "HEAD"), marks=_fingerprint(data), crash=crash)
    with open(data / STARTED, "a", encoding="utf8") as f:
        f.write(json.dumps(note) + "\n")


def crashes(data: Path) -> str | None:
    return "; then: ".join(s["crash"] for s in _starts(data) if s["crash"]) or None


def freeze(data: Path, folder: Path = FROZEN) -> None:
    """Uses round 1's pairs and traces of the open flights, and nothing else."""
    cache = data / "round1"
    both = [_load_pairs(f, cache) for f in OPEN]
    net = train(join([b[0] for b in both]), held_out=-1, extra=join([b[1] for b in both]))
    assert net.flights_used == set(OPEN)
    traces = [torch.load(cache / f"trace-{f}.pt", weights_only=True) for f in OPEN]
    known = sorted(round(float(v), 5) for t in traces for v in t["base"]["match"])
    scale = ranker(known)
    check = choose_thresholds([(as_trace(t["base"], "match", scale), [as_trace(p, "match", scale) for p in t["pushed"]]) for t in traces], LOST_M)
    folder.mkdir(exist_ok=True)
    write_weights(net, folder / "net.bin")
    limits = dict(no_at=round(check.no_at, 2), yes_at=round(check.yes_at, 2), max_spread=check.max_spread, known=known)
    (folder / "match.json").write_text(json.dumps(limits) + "\n")


def push_result(before, after, true_e, true_n) -> dict:
    """before: rows up to the push. after: rows from the push on."""
    r = [x for x in after if x.p is not None][-1]
    return dict(noticed=push_noticed(after, after[0].photo), wide=after[0].half_m > SEARCH_M or (bool(before) and before[-1].answer == "YES"),
                back=bool(np.hypot(r.e - true_e[r.photo], r.n - true_n[r.photo]) <= NEAR_M))


def measure(flight, net, limits: dict, marks: Marks) -> dict:
    """Everything the report needs from one flight. path_e and path_n already pass through the marks."""
    spots = {photo: spot for (f, photo), spot in marks.spots.items() if f == flight.number}
    scale = ranker(limits["known"])
    by_match = lambda f, i, position, seen: scale(believed_signals(seen, f.height[i], position)["match"])
    judges = {
        "network": (judge(net), lambda: LostCheck(NO_AT, YES_AT, MAX_SPREAD)),
        "match": (by_match, lambda: LostCheck(limits["no_at"], limits["yes_at"], limits["max_spread"])),
    }
    runs, pushes = {}, {}
    for name, (decide, check) in judges.items():
        snapshots = {at: None for at, _, _ in push_plan(flight.height, flight.number)}
        rows = runs[name] = run_flight(flight, decide, check(), snapshots=snapshots)
        pushes[name] = [push_result(rows[:at], after, flight.path_e, flight.path_n) for at, after, _ in run_pushes(flight, decide, snapshots, RECOVER_IN)]
    full = run_flight(flight, judges["network"][0], judges["network"][1](), full_votes=True)
    marked = []
    for photo, (e, n) in sorted(spots.items()):
        off = lambda x, y: float(np.hypot(x - e, y - n))
        log = flight.log_e[photo], flight.log_n[photo]
        a, b, c = runs["network"][photo], runs["match"][photo], full[photo]
        marked.append(dict(photo=photo, log=off(*log), alone=off(*best_place(flight, log, match_photo(flight, photo, log, BEST_MATCH_M))),
                           full=off(c.e, c.n), program=off(a.e, a.n), network=a.answer, match=b.answer, match_err=off(b.e, b.n)))
    return dict(flight=flight.number, marked=marked, pushes=pushes["network"], match_pushes=pushes["match"])


def _of(part: int, whole: int) -> str:
    return f"{part} of {whole} ({100 * part / whole:.0f}%)" if whole else "none"


def _range(rows: list[np.ndarray]) -> str:
    """rows: one array per flight with columns "counts as a hit" and "counts at all"."""
    share = lambda parts: (lambda x: float(x[:, 0].sum() / x[:, 1].sum()) if x[:, 1].sum() else float("nan"))(np.concatenate(parts))
    data = {k: r.astype(float) for k, r in enumerate(rows) if len(r)}
    hits, whole = (sum(r[:, k].sum() for r in data.values()) for k in (0, 1))
    if not whole:
        return "–"
    if hits in (0, whole):  # drawing again can't show what never happened
        return "too few to say"
    low, high = block_ranges(share, data, block=BLOCK)
    return f"{100 * low:.0f} to {100 * high:.0f}%"


def _pairs(items: list[dict], hit, use=lambda m: True) -> np.ndarray:
    return np.array([[use(m) and hit(m), use(m)] for m in items], bool).reshape(-1, 2)


def _line(*cells) -> str:
    return "| " + " | ".join(str(c) for c in cells) + " |"


def _table(head: list[str], rows: list[list]) -> list[str]:
    return ["", _line(*head), "|---" * len(head) + "|", *(_line(*r) for r in rows)]


def report(found: list[dict], crash: str | None, title: str = "The final test") -> str:
    def share(hit, use=lambda m: True, items="marked", only=None):
        rows = [_pairs(f[items], hit, use) for f in found if only is None or f is only]
        return rows, _of(int(sum(r[:, 0].sum() for r in rows)), int(sum(r[:, 1].sum() for r in rows)))

    meters = lambda values: f"{np.median(values):.1f} m" if len(values) else "–"
    every = [m for f in found for m in f["marked"]]
    shown = sum(len(f["marked"]) + f["cant_tell"] for f in found)
    out = [f"# {title}", "", "The rules were fixed before the run: [final-rules.md](../final-rules.md). There's no pass line.", ""]
    if crash:
        out += [f"It ran again after a crash: {crash}.", ""]
    out += [f"I could place {len(every)} of {shown} photos by hand. Near means within {NEAR_M} m, lost means more than {LOST_M} m off.", "", "## Where is it?"]
    rows = []
    for key, name in METHODS.items():
        parts, text = share(lambda m, key=key: m[key] <= NEAR_M)
        rows.append([name, text, _range(parts), meters([m[key] for m in every])])
    out += _table(["Method", "Within 5 m", "95% range", "Median error"], rows)
    rows, ends = [], []
    for f in found:
        last = f["marked"][-1] if f["marked"] else None
        each = lambda k: f"{share(lambda m: m[k] <= NEAR_M, only=f)[1]}, {meters([m[k] for m in f['marked']])}" if last else "–"
        rows.append([f["flight"], f"{len(f['marked'])} of {len(f['marked']) + f['cant_tell']}", *(each(k) for k in METHODS)])
        ends.append([f["flight"], *(f"{last[k]:.1f} m" if last else "–" for k in METHODS)])
    out += ["", "Flight by flight, the share within 5 m and the median error:"] + _table(["Flight", "Photos placed", *METHODS.values()], rows)
    out += ["", "How far off at the last marked photo:"] + _table(["Flight", *METHODS.values()], ends)
    out += ["", "## Does it know when it's lost?"]
    rows, each = [], []
    for key, (name, err) in JUDGES.items():
        no, lost = lambda m, k=key: m[k] == "NO", lambda m, e=err: m[e] > LOST_M
        (a, fine), (b, wrong), (c, missed) = share(no, lambda m: not lost(m)), share(lost, no), share(no, lost)
        rows.append([name, fine, _range(a), wrong, _range(b), missed])
    out += _table(["Judge", "NO when fine", "95% range", "NO but lost", "95% range", "Lost photos where it said NO"], rows)
    no, lost = lambda m: m["network"] == "NO", lambda m: m["program"] > LOST_M
    for f in found:
        each.append([f["flight"], share(lost, only=f)[1], share(no, lambda m: not lost(m), only=f)[1], share(lost, no, only=f)[1], share(no, lost, only=f)[1]])
    out += _table(["Flight", "Marked photos lost", "NO when fine", "NO but lost", "Lost photos where it said NO"], each)
    out += ["", "## After a push of 100 m"]
    line = lambda name, items="pushes", only=None: [
        name, share(lambda p: p["noticed"], items=items, only=only)[1], sum(p["wide"] for f in found if only is None or f is only for p in f[items]),
        share(lambda p: p["noticed"], lambda p: not p["wide"], items, only)[1], share(lambda p: p["back"], items=items, only=only)[1],
        share(lambda p: p["back"], lambda p: not p["wide"], items, only)[1]]
    out += _table(["Flight", "Noticed within 10 photos", "Began while it already searched wide", "Noticed, without those", "Back within 5 m", "Back, without those"],
                  [*(line(f["flight"], only=f) for f in found), line("all"), line("all, plain match score", "match_pushes")])
    ranges = [_range(share(lambda p, k=k: p[k], items="pushes")[0]) for k in ("noticed", "back")]
    out += ["", f"95% ranges for all flights: noticed {ranges[0]}, back {ranges[1]}.", ""]
    return "\n".join(out)


def browser_part(runs: list[dict]) -> str:
    total = {k: sum(r[k] for r in runs) for k in ("flown", "flownPlace", "flownAnswer")}
    pct = lambda k: f"{100 * total[k] / total['flown']:.2f}%"
    return (f"## The version in the browser\n\nIt ran on the same flights afterward, pushes included: {total['flown']} photos above 4 m. "
            f"Its place is within one map pixel on {pct('flownPlace')} of them, and its answer is the same on {pct('flownAnswer')}.\n")


def _limits() -> dict:
    return json.loads((FROZEN / "match.json").read_text())


def _one(number: int, data: Path, packed: Path, out: Path, practice: bool) -> None:
    """One flight, in its own process."""
    files = (PRACTICE_MARKS, PRACTICE_KEY) if practice else (MARKS, KEY)
    key = json.loads((data / files[1]).read_text())
    marks = load_marks(data / files[0], key)
    net = unseen_net(number, data) if practice else read_weights(FROZEN / "net.bin")
    home = pack_flight(number, data, packed, net, marks=files[0], key=files[1])
    flight = packed_flight(home)
    found = measure(flight, net.to("cuda" if torch.cuda.is_available() else "cpu"), _limits(), marks)
    found["cant_tell"] = len({photo for f, photo in key.values() if f == number}) - len(found["marked"])
    (out / f"{number}.json").write_text(json.dumps(found))


def run(flights, data: Path, packed: Path, out: Path, practice: bool) -> list[dict]:
    out.mkdir(parents=True, exist_ok=True)
    _spread_out(partial(_one, data=data, packed=packed, out=out, practice=practice), flights)
    return [json.loads((out / f"{f}.json").read_text()) for f in flights]


def compare_browser(flights, packed: Path) -> list[dict]:
    runs = []
    for f in flights:
        write_expected(f, packed)
        text = subprocess.run(["node", str(REPO / "web" / "test" / "parity.mjs"), str(f)], capture_output=True, text=True, check=True).stdout
        runs.append(json.loads(text))
    return runs


def main(argv=None) -> None:
    ask = argparse.ArgumentParser()
    what = ask.add_mutually_exclusive_group()
    what.add_argument("--freeze", action="store_true")
    what.add_argument("--practice", action="store_true")
    what.add_argument("--browser", action="store_true")
    ask.add_argument("--after-crash", metavar="WHAT_BROKE")
    a = ask.parse_args(argv)
    result = RESULTS / "final.md"
    if a.freeze:
        if _git(REPO, "tag", "--list", "final"):
            raise SystemExit("already frozen: the tag `final` exists")
        return freeze(DATA)
    if a.practice:
        out = DATA / "practice"
        text = report(run(PRACTICE, DATA, out / "packed", out, True), None, "Practice on two open flights, not a result")
        (out / "final.md").write_text(text, encoding="utf8")
        return print(text)
    if a.browser:
        text = result.read_text(encoding="utf8")
        if "## The version in the browser" not in text:
            result.write_text(text + "\n" + browser_part(compare_browser(SEALED, DATA / "packed")), encoding="utf8")
        return None
    marks = check_ready(REPO, DATA, result, a.after_crash)
    print(f"{len(marks.spots)} photos placed, {marks.cant_tell} can't tell", flush=True)
    note_start(REPO, DATA, a.after_crash)
    text = report(run(SEALED, DATA, DATA / "packed", DATA / "final", False), crashes(DATA))
    now = _starts(DATA)[-1]
    text += f"\nRun on {now['time']} with code {now['commit'][:12]}. Fingerprint of the marks: {now['marks'][:16]}.\n"
    result.write_text(text, encoding="utf8")
    print(text)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    main()

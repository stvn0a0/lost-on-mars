"""The Python version's answers on the packed flights. The browser version has to give the same ones.

python -m lostmars.reference           write expected.json and raw.bin for every packed flight
python -m lostmars.reference compare   how much the smaller pictures change the answers
"""
import io
import json
import sys
from functools import partial
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from .camera import DEV, flatten
from .fetch import DATA
from .flights import OPEN
from .gridfilter import GridFilter, State, run_flight
from .lostcheck import LostCheck
from .match import SIZE, _slide, load_photo, map_hp, prepared, to_px
from .net import judge, predict
from .pack import read_weights
from .run_step2 import RECOVER_IN, _spread_out, push_plan, run_pushes
from .score import NOTICE_WITHIN
from .track import Flight, load_flight

NO_AT, YES_AT, MAX_SPREAD = 0.45, 0.40, 5.0  # what Part 1 chose, the same for all 11 flights
LOST_M = 10.0


def packed_flight(home: Path) -> Flight:
    """A flight as the web page sees it: pictures made smaller, the rest as before."""
    home = Path(home)
    meta, blob = json.loads((home / "meta.json").read_text()), (home / "photos.bin").read_bytes()
    column = lambda k: np.array([p[k] for p in meta["photos"]], float)
    photos = [io.BytesIO(blob[p["offset"] : p["offset"] + p["size"]]) for p in meta["photos"]]
    camera = [np.array(v) if len(v) > 1 else v[0] for v in meta["camera"]]
    return Flight(
        number=meta["flight"], photos=photos, t=column("t"), log_e=column("logE"), log_n=column("logN"), height=column("height"),
        quat=column("quat"), heading=meta["heading"], path_e=column("trueE"), path_n=column("trueN"),
        map=np.asarray(Image.open(home / "map.jpg")), origin_px=tuple(meta["origin"]), sx=meta["sx"], sy=meta["sy"], camera=camera, skipped=0,
    )


def answers(flight: Flight, net) -> dict:
    """A normal run and Part 1's 20 pushes."""
    check, decide = LostCheck(NO_AT, YES_AT, MAX_SPREAD), judge(net.to(DEV))
    plain = lambda rows: [dict(photo=r.photo, e=r.e, n=r.n, spread=r.spread, p=r.p, answer=r.answer, half=r.half_m, weight=r.weight) for r in rows]
    moments = push_plan(flight.height, flight.number)
    snapshots = {at: None for at, _, _ in moments}
    out = dict(rows=plain(run_flight(flight, decide, check, snapshots=snapshots)), pushes=[])
    for (at, de, dn), (_, rows, _) in zip(moments, run_pushes(flight, decide, snapshots, RECOVER_IN)):
        out["pushes"].append(dict(at=at, de=de, dn=dn, rows=plain(rows)))
    return out


def share_within(a: dict, b: dict, meters: float) -> float:
    return float(np.mean([np.hypot(x["e"] - y["e"], x["n"] - y["n"]) <= meters for x, y in zip(a["rows"], b["rows"], strict=True)]))


def tally(run: dict, true_e, true_n) -> dict:
    use = [r for r in run["rows"] if r["p"] is not None]
    lost = np.array([np.hypot(r["e"] - true_e[r["photo"]], r["n"] - true_n[r["photo"]]) > LOST_M for r in use])
    no = np.array([r["answer"] == "NO" for r in use])
    noticed = sum(any(r["answer"] == "YES" for r in p["rows"][:NOTICE_WITHIN]) for p in run["pushes"])
    return dict(fine=int((~lost).sum()), no_fine=int((no & ~lost).sum()), no=int(no.sum()), no_wrong=int((no & lost).sum()), noticed=noticed, pushes=len(run["pushes"]))


def write_expected(number: int, packed: Path) -> None:
    home = Path(packed) / str(number)
    flight = packed_flight(home)
    (home / "expected.json").write_text(json.dumps(answers(flight, read_weights(home / "net.bin"))))
    pictures = [flight.map.astype(np.uint8).tobytes()] + [load_photo(p).cpu().numpy().astype(np.uint8).tobytes() for p in flight.photos]
    (home / "raw.bin").write_bytes(b"".join(pictures))


def write_parts(packed: Path, number: int = 27, photos=(5, 77, 148)) -> None:
    """Halfway results of one flight, to check each C++ part on its own."""
    home = Path(packed) / str(number)
    flight, net, net_of = packed_flight(home), read_weights(home / "net.bin").to(DEV), {}
    save = lambda name, t: (home / f"part-{name}.bin").write_bytes(np.asarray(torch.as_tensor(t).cpu(), "<f4").tobytes())
    for i in photos:
        flat, mask = flatten(load_photo(flight.photos[i]), flight.quat[i], flight.height[i], flight.heading, flight.sx, flight.sy, SIZE)
        save(f"flat-{i}", flat), save(f"mask-{i}", mask)
        x, y = (round(v) for v in to_px(flight, (flight.path_e[i], flight.path_n[i])))
        texture, m = prepared(flight, i)
        save(f"scores-{i}", _slide(texture, m, map_hp(flight), (x, y), 40).amax(0))
        net_of[i] = [x, y]
    x, y = 150, 90  # the window hangs over the map's corner
    texture, m = prepared(flight, 77)
    save("scores-edge", _slide(texture, m, map_hp(flight), (x, y), 120).amax(0))
    pairs = torch.load(DATA / "round1" / f"pairs-{number}.pt", weights_only=True)["x"][0]
    pairs = pairs[torch.linspace(0, len(pairs) - 1, 200).long()]
    save("pairs", pairs), save("chances", predict(net, pairs.to(DEV)))
    # photos off for ten steps, then on again
    state, rows = State(GridFilter(), LostCheck(NO_AT, YES_AT, MAX_SPREAD)), []
    heights = flight.height.copy()
    flight.height[60:70] = 0  # below 4 m is the same as no photo
    rows = run_flight(flight, judge(net), first=0, last=90, state=state)
    flight.height[:] = heights
    (home / "parts.json").write_text(json.dumps(dict(places=net_of, edge=[x, y], off=[[r.e, r.n, r.spread, r.answer] for r in rows])))


def write_original(number: int, packed: Path) -> None:
    home = Path(packed) / str(number)
    (home / "original.json").write_text(json.dumps(answers(load_flight(number, DATA), read_weights(home / "net.bin"))))


def compare(packed: Path) -> bool:
    """The rule in the plan: 95% of photos within 1 m, and no rate moves by more than 3 points."""
    total, near = {"original": {}, "expected": {}}, []
    for f in OPEN:
        home = packed / str(f)
        run = {k: json.loads((home / f"{k}.json").read_text()) for k in total}
        flight = packed_flight(home)
        near += [share_within(run["original"], run["expected"], 1.0)] * len(flight.photos)
        for k in total:
            for name, v in tally(run[k], flight.path_e, flight.path_n).items():
                total[k][name] = total[k].get(name, 0) + v
        print(f"flight {f}: {100 * share_within(run['original'], run['expected'], 1.0):.0f}% of photos within 1 m")
    rate = lambda t: np.array([t["no_fine"] / t["fine"], t["no_wrong"] / max(t["no"], 1), t["noticed"] / t["pushes"]]) * 100
    a, b = rate(total["original"]), rate(total["expected"])
    print("NO when fine, wrong NO, pushes noticed (%):", a.round(1), "->", b.round(1))
    ok = np.mean(near) >= 0.95 and np.abs(a - b).max() <= 3
    print(f"{100 * np.mean(near):.1f}% within 1 m overall:", "good enough" if ok else "NOT good enough")
    return bool(ok)


if __name__ == "__main__":
    packed = DATA / "packed"
    _spread_out(partial(write_expected, packed=packed), OPEN)
    write_parts(packed)
    if "compare" in sys.argv:
        _spread_out(partial(write_original, packed=packed), OPEN)
        compare(packed)

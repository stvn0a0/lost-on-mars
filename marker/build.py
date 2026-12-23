"""Build the marking page: one HTML file with everything inside.

python marker/build.py open-2

The first batch showed single photos. Most were impossible to place, so this one joins each photo with its neighbors.
"""
import base64
import io
import json
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from lostmars.camera import flatten
from lostmars.fetch import DATA
from lostmars.flights import MARKED, SEALED
from lostmars.match import _blur, _piece, load_photo, to_px
from lostmars.track import Flight, load_flight

HERE = Path(__file__).resolve().parent
APART = 10  # places between the two showings of a repeated photo
HALF_MAP_M, SHIFT_M = 90, 30
SHARPER = 2  # the photos are sharper than the map, so show them with twice the pixels
SOFTEN = 0.6  # but not too sharp, or they stop looking like the map
TILE, STRIP = 208, 440  # map pixels: one photo, and the whole strip
REACH_M = 28
# name: flights, photos from each, hidden repeats, random seed
BATCHES = {"open-2": (MARKED, 8, 10, 20261223), "sealed": (SEALED, 15, 0, 20261224)}


def pick(flight: Flight, count: int) -> list[int]:
    """Photos evenly spaced over the time spent above 4 m."""
    up = np.flatnonzero(flight.height >= 4)
    wanted = np.linspace(flight.t[up[0]], flight.t[up[-1]], count)
    return [int(up[np.abs(flight.t[up] - w).argmin()]) for w in wanted]


def plan(picked: dict[int, list[int]], repeats: int, seed: int) -> list[tuple[int, int]]:
    """Shuffled order in which some photos come back at least 10 places later."""
    rng = np.random.default_rng(seed)
    photos = [(f, i) for f, ii in picked.items() for i in ii]
    photos = [photos[k] for k in rng.permutation(len(photos))]
    again = photos[:repeats]  # early ones, so there is room for the second showing
    order = list(photos)
    for item in again:
        first = order.index(item)
        order.insert(int(rng.integers(first + APART, len(order) + 1)), item)
    return order


def data_url(img: Image.Image, kind: str, **how) -> str:
    out = io.BytesIO()
    img.save(out, kind, **how)
    return f"data:image/{kind.lower()};base64," + base64.b64encode(out.getvalue()).decode()


def stretch(values: np.ndarray, use: np.ndarray) -> np.ndarray:
    low, high = np.percentile(values[use], [1, 99])
    return (np.clip((values - low) / (high - low + 1e-6), 0, 1) * 255).astype(np.uint8)


def neighbors(flight: Flight, i: int, reach_m: float) -> list[int]:
    """Photos just before and after this one, as long as they stay close. A later pass over the same spot doesn't count."""
    found = [i]
    for step in (-1, 1):
        j = i + step
        while 0 <= j < len(flight.photos) and np.hypot(flight.log_e[j] - flight.log_e[i], flight.log_n[j] - flight.log_n[i]) <= reach_m:
            if flight.height[j] >= 3:
                found.append(j)
            j += step
    return sorted(found)


def flat_photo(flight: Flight, j: int) -> tuple[np.ndarray, np.ndarray]:
    k = SHARPER
    flat, mask = flatten(load_photo(flight.photos[j]), flight.quat[j], flight.height[j], flight.heading,
                         flight.sx / k, flight.sy / k, TILE * k)
    shading = _blur(flat, 15 * k) / (_blur(mask, 15 * k) + 1e-4)  # even out the lens's bright middle and dark rim
    flat = _blur((flat - 0.85 * shading) * mask, SOFTEN * k) / (_blur(mask, SOFTEN * k) + 1e-4)
    return (flat * mask).cpu().numpy(), mask.cpu().numpy()


def strip(flight: Flight, i: int) -> tuple[np.ndarray, np.ndarray]:
    """One photo joined with its neighbors, centered on it.

    The log places the neighbors. It drifts little over a few seconds, and the map is not used at all.
    """
    k, size, n = SHARPER, TILE * SHARPER, STRIP * SHARPER
    total, weight = np.zeros((n, n)), np.zeros((n, n))
    y, x = np.mgrid[:size, :size] - (size - 1) / 2
    middle = np.exp(-(x**2 + y**2) / (2 * (8 / flight.sy * k) ** 2)) + 1e-4  # trust each photo most near its center
    for j in neighbors(flight, i, REACH_M):
        flat, mask = flat_photo(flight, j)
        left = round(n / 2 + (flight.log_e[j] - flight.log_e[i]) / flight.sx * k - size / 2)
        top = round(n / 2 - (flight.log_n[j] - flight.log_n[i]) / flight.sy * k - size / 2)
        r0, c0, r1, c1 = max(top, 0), max(left, 0), min(top + size, n), min(left + size, n)
        cut = slice(r0 - top, r1 - top), slice(c0 - left, c1 - left)
        w = (mask * middle)[cut]
        total[r0:r1, c0:c1] += flat[cut] * w
        weight[r0:r1, c0:c1] += w
    return total / np.maximum(weight, 1e-9), weight > 0


def strip_picture(flight: Flight, i: int) -> str:
    picture, seen = strip(flight, i)
    wide = 12 * SHARPER  # the ground is brightest straight below the sun's line, which makes a glowing streak
    t, m = torch.as_tensor(picture * seen).float(), torch.as_tensor(seen).float()
    picture = picture - 0.9 * (_blur(t, wide) / (_blur(m, wide) + 1e-4)).numpy()
    grey = stretch(picture, seen)
    return data_url(Image.fromarray(np.dstack([grey, grey, grey, seen * np.uint8(255)])), "WEBP", quality=80)


def map_picture(flight: Flight, center_en) -> tuple[str, float, float]:
    """The map around a point, and the exact point its center shows."""
    x, y = (round(v) for v in to_px(flight, center_en))
    half = int(HALF_MAP_M / flight.sy)
    piece = _piece(torch.as_tensor(flight.map).float(), x - half, y - half, x + half, y + half).numpy()
    e, n = (x - flight.origin_px[0]) * flight.sx, -(y - flight.origin_px[1]) * flight.sy
    return data_url(Image.fromarray(stretch(piece, piece > 0)), "JPEG", quality=90), e, n


def build(batch: str, out: Path) -> None:
    if batch not in BATCHES:
        raise SystemExit(f"no batch called {batch}")
    chosen, per_flight, repeats, seed = BATCHES[batch]
    rng = np.random.default_rng(seed)
    flights = {f: load_flight(f, DATA, why="mark") for f in chosen}
    order = plan({f: pick(fl, per_flight) for f, fl in flights.items()}, repeats, seed)
    items, key = [], {}
    for number, i in order:
        flight = flights[number]
        r, a = SHIFT_M * np.sqrt(rng.random()), 2 * np.pi * rng.random()
        near = flight.path_e[i] + r * np.cos(a), flight.path_n[i] + r * np.sin(a)
        ground, e0, n0 = map_picture(flight, near)
        name = rng.bytes(6).hex()
        key[name] = [number, i]
        items.append(dict(id=name, e0=round(e0, 3), n0=round(n0, 3), sx=flight.sx, sy=flight.sy,
                          strip_png=strip_picture(flight, i), map_png=ground))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    page = (HERE / "marker.html").read_text(encoding="utf8")
    page = page.replace("/*MARKER_JS*/", (HERE / "marker.js").read_text(encoding="utf8"))
    page = page.replace("/*ITEMS*/", json.dumps(items)).replace("/*BATCH*/", batch)
    (out / f"mark-{batch}.html").write_text(page, encoding="utf8")
    (out / f"key-{batch}.json").write_text(json.dumps(key, indent=1))
    print(f"{len(items)} photos, {(out / f'mark-{batch}.html').stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "open-2", HERE / "out")

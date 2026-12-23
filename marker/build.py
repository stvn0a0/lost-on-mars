"""Build the marking page: one HTML file with everything inside.

python marker/build.py open
"""
import base64
import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from lostmars.camera import flatten
from lostmars.fetch import DATA
from lostmars.flights import MARKED
from lostmars.match import _blur, _piece, load_photo, to_px
from lostmars.track import Flight, load_flight

HERE = Path(__file__).resolve().parent
PER_FLIGHT, REPEATS, APART = 8, 10, 10
HALF_MAP_M, SHIFT_M = 75, 30
SHARPER = 4  # the photo is far sharper than the map, so show it with 4 times the pixels
SEED = 20261222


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


def photo_picture(flight: Flight, i: int) -> str:
    flat, mask = flatten(
        load_photo(flight.photos[i]), flight.quat[i], flight.height[i], flight.heading,
        flight.sx / SHARPER, flight.sy / SHARPER, 144 * SHARPER,
    )
    shading = _blur(flat, 60) / (_blur(mask, 60) + 1e-4)  # even out the lens's bright middle and dark rim
    flat, seen = (flat - 0.85 * shading).cpu().numpy(), mask.cpu().numpy() > 0
    grey = stretch(flat, seen)
    return data_url(Image.fromarray(np.dstack([grey, grey, grey, seen * np.uint8(255)])), "WEBP", quality=82)


def map_picture(flight: Flight, center_en) -> tuple[str, float, float]:
    """The map around a point, and the exact point its center shows."""
    import torch

    x, y = (round(v) for v in to_px(flight, center_en))
    half = int(HALF_MAP_M / flight.sy)
    piece = _piece(torch.as_tensor(flight.map).float(), x - half, y - half, x + half, y + half).numpy()
    e, n = (x - flight.origin_px[0]) * flight.sx, -(y - flight.origin_px[1]) * flight.sy
    return data_url(Image.fromarray(stretch(piece, piece > 0)), "JPEG", quality=90), e, n


def build(batch: str, out: Path) -> None:
    if batch != "open":
        raise SystemExit("only the open batch exists until the final test")
    rng = np.random.default_rng(SEED)
    flights = {f: load_flight(f, DATA) for f in MARKED}
    order = plan({f: pick(fl, PER_FLIGHT) for f, fl in flights.items()}, REPEATS, SEED)
    items, key = [], {}
    for number, i in order:
        flight = flights[number]
        r, a = SHIFT_M * np.sqrt(rng.random()), 2 * np.pi * rng.random()
        near = flight.path_e[i] + r * np.cos(a), flight.path_n[i] + r * np.sin(a)
        ground, e0, n0 = map_picture(flight, near)
        name = rng.bytes(6).hex()
        key[name] = [number, i]
        items.append(dict(id=name, e0=round(e0, 3), n0=round(n0, 3), sx=flight.sx, sy=flight.sy,
                          photo_png=photo_picture(flight, i), map_png=ground))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    page = (HERE / "marker.html").read_text(encoding="utf8")
    page = page.replace("/*MARKER_JS*/", (HERE / "marker.js").read_text(encoding="utf8"))
    page = page.replace("/*ITEMS*/", json.dumps(items)).replace("/*BATCH*/", batch)
    (out / f"mark-{batch}.html").write_text(page, encoding="utf8")
    (out / f"key-{batch}.json").write_text(json.dumps(key, indent=1))
    print(f"{len(items)} photos, {(out / f'mark-{batch}.html').stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "open", HERE / "out")

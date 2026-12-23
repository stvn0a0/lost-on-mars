"""Pictures for the page's "How it works", made by the real program.

python -m lostmars.pictures
"""
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from .camera import flatten
from .fetch import DATA
from .match import load_photo, match_photo, to_px
from .reference import packed_flight

OUT = Path(__file__).resolve().parents[2] / "web" / "pictures"
NUMBER, PHOTO, SIDE = 27, 77, 480
MARS = np.array([226, 180, 140]) / 255


def grey(a, seen=None) -> np.ndarray:
    a = np.asarray(a, float)
    low, high = np.percentile(a[seen] if seen is not None else a, [1, 99])
    return np.clip((a - low) / (high - low + 1e-6), 0, 1)


def save(rgb: np.ndarray, name: str) -> None:
    img = Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8))
    img.resize((SIDE, round(SIDE * img.height / img.width)), Image.LANCZOS).save(OUT / f"{name}.webp", quality=84)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    flight, i = packed_flight(DATA / "packed" / str(NUMBER)), PHOTO
    photo = load_photo(flight.photos[i])
    save(np.repeat(grey(photo.cpu())[:, 80:560, None], 3, 2), "1-photo")
    k = 4
    flat, mask = flatten(photo, flight.quat[i], flight.height[i], flight.heading, flight.sx / k, flight.sy / k, 144 * k)
    flat, seen = flat.cpu().numpy(), mask.cpu().numpy() > 0
    save(np.where(seen[..., None], grey(flat, seen)[..., None], np.array([42, 47, 56]) / 255), "2-flat")
    log = (flight.log_e[i], flight.log_n[i])
    scores = match_photo(flight, i, log, 40.0).cpu().numpy()
    # dusk blue to pale yellow, brightest where the match is best
    s = np.clip((scores - np.percentile(scores, 20)) / (scores.max() - np.percentile(scores, 20)), 0, 1)[..., None] ** 1.5
    a, b, c = (np.array(v) / 255 for v in ([42, 47, 56], [196, 110, 92], [255, 244, 200]))
    save(np.where(s < 0.5, a + (b - a) * s * 2, b + (c - b) * (s * 2 - 1)), "3-scores")
    row, col = divmod(int(scores.argmax()), scores.shape[1])
    x, y = (round(v) for v in to_px(flight, log))
    x, y, r = x + col - scores.shape[1] // 2, y + row - scores.shape[0] // 2, 110
    ground = grey(flight.map[y - r : y + r, x - r : x + r])[..., None] * MARS
    ground = np.asarray(Image.fromarray((ground * 255).astype(np.uint8)).resize((r * 2 * k,) * 2, Image.BICUBIC)) / 255
    at, piece = r * k - 72 * k, ground[r * k - 72 * k : r * k + 72 * k, r * k - 72 * k : r * k + 72 * k]
    ground[at : at + 144 * k, at : at + 144 * k] = np.where(seen[..., None], grey(flat, seen)[..., None], piece)
    save(ground, "4-placed")


if __name__ == "__main__":
    torch.manual_seed(0)
    main()

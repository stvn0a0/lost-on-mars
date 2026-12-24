"""Slide a flattened photo over the orbital map and score every place."""
import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image

from .camera import DEV, flatten, tensor
from .flights import refuse_sealed
from .track import Flight

SIZE = 144  # map pixels, about 35 m
HEIGHTS = (0.9, 1.0, 1.1)  # the logged height is a bit off, so try three


def _blur(x: torch.Tensor, sigma: float) -> torch.Tensor:
    """Works on one picture or a stack of them."""
    half = int(3 * sigma)
    k = torch.exp(-(torch.arange(-half, half + 1, device=x.device) ** 2) / (2 * sigma**2)).float()
    k /= k.sum()
    y = x.reshape(-1, 1, *x.shape[-2:])
    y = F.conv2d(y, k[None, None, None], padding=(0, half))
    return F.conv2d(y, k[None, None, :, None], padding=(half, 0)).reshape(x.shape)


def highpass(img: torch.Tensor, mask: torch.Tensor | None = None) -> torch.Tensor:
    """Keep rocks and ripples, drop slow changes in brightness."""
    mask = torch.ones_like(img) if mask is None else mask
    smooth = lambda s: _blur(img * mask, s) / (_blur(mask, s) + 1e-4)
    return (smooth(1.0) - smooth(12.0)) * mask


def _piece(img: torch.Tensor, x0: int, y0: int, x1: int, y1: int) -> torch.Tensor:
    """A window of the map. Whatever hangs over the edge is empty."""
    out = torch.zeros(y1 - y0, x1 - x0, device=img.device)
    h, w = img.shape
    a, b, c, d = max(x0, 0), max(y0, 0), min(x1, w), min(y1, h)
    if a < c and b < d:
        out[b - y0 : d - y0, a - x0 : c - x0] = img[b:d, a:c]
    return out


def _slide(texture, mask, map_hp, center_px, half_px: int) -> torch.Tensor:
    """Agreement of each picture in a stack with the map, at every place around the rounded center."""
    x, y = round(float(center_px[0])), round(float(center_px[1]))
    r = half_px + texture.shape[-1] // 2
    region = _piece(map_hp, x - r, y - r, x + r, y + r)
    shape = region.shape
    n = mask.sum((1, 2), keepdim=True).clamp(min=1)
    t = (texture - (texture * mask).sum((1, 2), keepdim=True) / n) * mask
    big = torch.fft.rfft2(torch.stack([region, region * region]))
    small = torch.conj(torch.fft.rfft2(torch.stack([mask, t]), s=shape))
    parts = torch.stack([big[0] * small[0], big[1] * small[0], big[0] * small[1]])
    side = 2 * half_px + 1
    total, square, cross = torch.fft.irfft2(parts, s=shape)[..., :side, :side]
    spread = (square - total**2 / n).clamp(min=1e-1)
    return cross / torch.sqrt(spread * (t * t).sum((1, 2), keepdim=True).clamp(min=1e-6))


def scores(flat, mask, map_hp, center_px, half_px: int) -> torch.Tensor:
    """Agreement (at most 1) at every map pixel within half_px of the rounded center."""
    return _slide(highpass(flat, mask)[None], mask[None], map_hp, center_px, half_px)[0]


def load_photo(file) -> torch.Tensor:
    return tensor(np.asarray(Image.open(file).convert("L")))


def map_hp(flight: Flight) -> torch.Tensor:
    if not hasattr(flight, "_map_hp"):
        flight._map_hp = highpass(tensor(flight.map))
    return flight._map_hp


def to_px(flight: Flight, en) -> tuple[float, float]:
    return flight.origin_px[0] + en[0] / flight.sx, flight.origin_px[1] - en[1] / flight.sy


def prepared(flight: Flight, i: int) -> tuple[torch.Tensor, torch.Tensor]:
    """Photo i as pieces of map at the three heights: texture and mask. Kept, because pushes reuse photos."""
    refuse_sealed(getattr(flight, "number", None))
    kept = flight.__dict__.setdefault("_prepared", {})
    if i not in kept:
        photo = load_photo(flight.photos[i])
        each = [flatten(photo, flight.quat[i], flight.height[i] * k, flight.heading, flight.sx, flight.sy, SIZE) for k in HEIGHTS]
        flat, mask = (torch.stack(v) for v in zip(*each))
        kept[i] = highpass(flat, mask), mask
    return kept[i]


def match_photo(flight: Flight, i: int, center_en, half_m: float) -> torch.Tensor:
    texture, mask = prepared(flight, i)
    return _slide(texture, mask, map_hp(flight), to_px(flight, center_en), int(half_m / flight.sy)).amax(0)


def places(flight: Flight, center_en, side: int) -> tuple[np.ndarray, np.ndarray]:
    """East of every column and north of every row of a score window."""
    x, y = (round(v) for v in to_px(flight, center_en))
    step = np.arange(side) - side // 2
    return (x + step - flight.origin_px[0]) * flight.sx, -(y + step - flight.origin_px[1]) * flight.sy


def best_place(flight: Flight, center_en, s: torch.Tensor) -> tuple[float, float]:
    e, n = places(flight, center_en, s.shape[0])
    row, col = divmod(int(s.argmax()), s.shape[1])
    return float(e[col]), float(n[row])

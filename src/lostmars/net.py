"""A small network that looks at a photo and a piece of map and says whether they show the same place."""
import copy
from dataclasses import dataclass

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from .camera import DEV
from .match import HEIGHTS, _blur, _piece, flat_photo, highpass, map_hp, match_photo, places, scores, to_px
from .score import auc

SIDE = 64  # pixels of 0.5 m, so 32 m
RIGHT_M, WRONG_M = 5.0, 10.0
APART_M = 5.0
HARD, WINDOW_M, LOWEST_M = 5, 60.0, 4.0


@dataclass
class Pairs:
    x: torch.Tensor  # n x 3 x 64 x 64: photo, map, where the photo shows ground
    y: torch.Tensor  # 1 same place, 0 different place
    flight: torch.Tensor
    distance: torch.Tensor  # meters between the place and the truth


def join(parts: list[Pairs]) -> Pairs:
    return Pairs(*(torch.cat([getattr(p, k) for p in parts]) for k in ("x", "y", "flight", "distance")))


def _stack(flat: torch.Tensor, mask: torch.Tensor, ground: torch.Tensor) -> torch.Tensor:
    """Both pictures at 0.5 m per pixel, each scaled to the same strength of texture."""
    cut = slice(72 - SIDE, 72 + SIDE)
    small = lambda t: F.avg_pool2d(t[cut, cut][None, None], 2)[0, 0]
    m = (small(mask) > 0.99).float()

    def even(t):
        t = small(t) * m
        middle = t.sum() / m.sum().clamp(min=1)
        t = (t - middle) * m
        return t / torch.sqrt((t * t).sum() / m.sum().clamp(min=1) + 1e-3)

    return torch.stack([even(highpass(flat, mask)), even(ground), m])


def patches(flight, i: int, position_en) -> torch.Tensor:
    """Photo i next to the map at a position, after sliding up to 3 m to where they agree best."""
    x, y = (round(v) for v in to_px(flight, position_en))
    half = int(3 / flight.sy)
    best = None
    for k in HEIGHTS:
        s = scores(*flat_photo(flight, i, k), map_hp(flight), (x, y), half)
        top = float(s.max())
        if best is None or top > best[0]:
            row, col = divmod(int(s.argmax()), s.shape[1])
            best = top, k, x + col - half, y + row - half
    _, k, x, y = best
    flat, mask = flat_photo(flight, i, k)
    return _stack(flat, mask, _piece(map_hp(flight), x - 72, y - 72, x + 72, y + 72))


def _peaks(s: torch.Tensor, blocked: torch.Tensor, count: int, reach_px: int) -> list[tuple[int, int]]:
    """The best few places that aren't blocked and aren't next to each other."""
    s, found = s.masked_fill(blocked, -9), []
    for _ in range(count):
        if float(s.max()) <= -9:
            break
        row, col = divmod(int(s.argmax()), s.shape[1])
        found.append((row, col))
        s[max(row - reach_px, 0) : row + reach_px + 1, max(col - reach_px, 0) : col + reach_px + 1] = -9
    return found


def make_pairs(flight, truth_en, every: int = 1, seed: int = 0) -> Pairs:
    """One right place per photo, the matcher's own best wrong places, and one random wrong place."""
    rng, x, y, away = np.random.default_rng(seed + flight.number), [], [], []
    for i in range(0, len(flight.photos), every):
        if flight.height[i] < LOWEST_M:
            continue
        true = float(truth_en[0][i]), float(truth_en[1][i])
        s = match_photo(flight, i, true, WINDOW_M)
        east, north = places(flight, true, s.shape[0])
        far = torch.as_tensor(np.hypot(east[None] - true[0], north[:, None] - true[1]), device=s.device)
        spots = []
        for row, col in _peaks(s, far > RIGHT_M, 1, 1):
            around = s[max(row - 1, 0) : row + 2, max(col - 1, 0) : col + 2]
            if float(s[row, col]) >= float(around.max()):  # a real peak, not the side of a hill outside
                spots.append((1.0, row, col))
        spots += [(0.0, r, c) for r, c in _peaks(s, far <= WRONG_M + 3, HARD, int(APART_M / flight.sy))]
        free = torch.nonzero(far > WRONG_M + 3)
        spots.append((0.0, *(int(v) for v in free[rng.integers(len(free))])))
        for label, row, col in spots:
            x.append(patches(flight, i, (east[col], north[row])))
            y.append(label)
            away.append(float(far[row, col]))
    n = len(y)
    return Pairs(torch.stack(x), torch.tensor(y, device=DEV), torch.full((n,), flight.number), torch.tensor(away))


def map_pairs(flight, n: int, seed: int = 0) -> Pairs:
    """Practice pairs made from the map alone: a piece of it, spoiled a little, stands in for the photo."""
    rng = np.random.default_rng(seed * 100 + flight.number)
    ground, hp = torch.tensor(flight.map, dtype=torch.float32, device=DEV), map_hp(flight)
    real = [i for i in range(len(flight.photos)) if flight.height[i] >= LOWEST_M]
    height, width = ground.shape
    spot = lambda: (int(rng.integers(100, width - 100)), int(rng.integers(100, height - 100)))
    x, y = [], []
    for j in range(n):
        a, b = spot()
        turn = np.radians(rng.uniform(-5, 5))
        turned = torch.tensor([[[np.cos(turn), -np.sin(turn), 0], [np.sin(turn), np.cos(turn), 0]]], dtype=torch.float32, device=DEV)
        piece = _piece(ground, a - 72, b - 72, a + 72, b + 72)
        fake = F.grid_sample(piece[None, None], F.affine_grid(turned, (1, 1, 144, 144), align_corners=False), align_corners=False)[0, 0]
        fake = _blur(fake, rng.uniform(0.4, 1.5)) * rng.uniform(0.6, 1.5) + rng.uniform(-30, 30)
        noise = torch.tensor(rng.normal(size=(144, 144)), dtype=torch.float32, device=DEV)
        fake = fake + _blur(noise, 1.0) * rng.uniform(5, 40)
        mask = flat_photo(flight, int(rng.choice(real)))[1]
        same = j % 2 == 0
        if not same:
            while True:
                c, d = spot()
                if np.hypot((c - a) * flight.sx, (d - b) * flight.sy) > WRONG_M + 3:
                    break
            a, b = c, d
        x.append(_stack(fake * mask, mask, _piece(hp, a - 72, b - 72, a + 72, b + 72)))
        y.append(float(same))
    y = torch.tensor(y, device=DEV)
    return Pairs(torch.stack(x), y, torch.full((n,), flight.number), torch.where(y.cpu() > 0, 0.0, 99.0))


class MatchNet(nn.Module):
    def __init__(self):
        super().__init__()

        def layer(a, b, size=3):
            return nn.Sequential(nn.Conv2d(a, b, size, padding=size // 2, bias=False), nn.BatchNorm2d(b), nn.ReLU(), nn.MaxPool2d(2))

        self.see = nn.Sequential(layer(4, 32, 5), layer(32, 48), layer(48, 64), layer(64, 96))
        self.decide = nn.Sequential(nn.Dropout(0.3), nn.Linear(192, 1))
        self.flights_used: set[int] = set()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # The fourth picture is photo times map: bright where both agree.
        seen = self.see(torch.cat([x, x[:, :1] * x[:, 1:2]], 1))
        return self.decide(torch.cat([seen.mean((2, 3)), seen.amax((2, 3))], 1))[:, 0]


def _shake(x: torch.Tensor) -> torch.Tensor:
    """Turn and mirror both pictures together, and spoil the photo a little."""
    if torch.rand(()) < 0.5:
        x = x.flip(3)
    x = torch.rot90(x, int(torch.randint(4, ())), (2, 3)).clone()
    gain = torch.rand(len(x), 1, 1, device=x.device) * 0.6 + 0.7
    x[:, 0] = (x[:, 0] * gain + 0.15 * torch.randn_like(x[:, 0])) * x[:, 2]
    return x


def predict(net: MatchNet, x: torch.Tensor) -> torch.Tensor:
    net.eval()
    with torch.no_grad():
        return torch.cat([torch.sigmoid(net(part)) for part in x.split(1024)])


def train(pairs: Pairs, held_out: int, seed: int = 0, epochs: int = 20, extra: Pairs | None = None) -> MatchNet:
    """Never touches the held-out flight. Keeps the epoch that did best on one more flight set aside."""
    torch.manual_seed(seed)
    names = [f for f in sorted(set(pairs.flight.tolist())) if f != held_out]
    inner = names[0]
    learn, look = torch.isin(pairs.flight, torch.tensor(names[1:])), pairs.flight == inner
    x, y = pairs.x[learn.to(DEV)], pairs.y[learn.to(DEV)]
    if extra is not None:
        ok = torch.isin(extra.flight, torch.tensor(names[1:])).to(DEV)
        x, y = torch.cat([x, extra.x[ok]]), torch.cat([y, extra.y[ok]])
    net = MatchNet().to(DEV)
    net.flights_used = set(names)
    steps = max(1, len(y) // 128)
    opt = torch.optim.AdamW(net.parameters(), lr=2e-3, weight_decay=0.02)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, 4e-3, total_steps=steps * epochs)
    even = torch.where(y > 0, 1 / y.sum().clamp(min=1), 1 / (1 - y).sum().clamp(min=1))
    best = (-1.0, None)
    for _ in range(epochs):
        net.train()
        for pick in torch.multinomial(even, steps * 128, replacement=True).split(128):
            loss = F.binary_cross_entropy_with_logits(net(_shake(x[pick])), y[pick])
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
        value = auc(predict(net, pairs.x[look.to(DEV)]).cpu().numpy(), (pairs.y[look.to(DEV)] > 0).cpu().numpy())
        if value >= best[0]:
            best = value, copy.deepcopy(net.state_dict())
    if best[1] is not None:
        net.load_state_dict(best[1])
    net.eval()
    return net


def judge(net: MatchNet):
    """For the filter: the chance that photo i was taken at a position."""

    def chance(flight, i: int, position_en) -> float:
        return float(predict(net, patches(flight, i, position_en)[None])[0])

    return chance

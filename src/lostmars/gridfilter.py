"""Keep a grid of "how far has the log drifted?" and update it with every photo."""
import copy
from dataclasses import dataclass

import numpy as np
import torch
import torch.nn.functional as F

from .camera import DEV
from .flights import refuse_sealed
from .match import _blur, match_photo, places

DRIFT_M = 0.4  # how far the log may wander between two photos
SHARPNESS = 20.0  # how strongly a better match is preferred
FLOOR = 0.02  # any photo may be plain wrong
LOWEST_M = 4.0
SEARCH_M, WIDE_M = 60.0, 150.0
FOOTPRINT = 1.5  # radius of the ground one photo shows, in heights above ground


def new_ground(moved_m: float, radius_m: float) -> float:
    """Share of a circle that the same circle, moved_m away, did not cover."""
    x = min(moved_m / (2 * radius_m), 1.0)
    return float(1 - 2 / np.pi * (np.arccos(x) - x * np.sqrt(1 - x * x)))


def vote_weight(new: float) -> float:
    """Neighboring photos share their mistakes. A photo gets a full vote once a quarter of its ground is new.

    Voting by new ground alone was too timid: flight 27 ended 9 m off. Full votes every time were too
    bold: on flight 26 a quarter of the sure answers were wrong.
    """
    return min(1.0, 4 * new)


class GridFilter:
    def __init__(self, cell_m: float = 0.5, half_m: float = 200, start_m: float = 1.0):
        self.cell, self.k = cell_m, int(half_m / cell_m)
        axis = (torch.arange(2 * self.k + 1, device=DEV) - self.k) * cell_m
        self.n, self.e = torch.meshgrid(-axis, axis, indexing="ij")
        self.p = torch.exp(-(self.e**2 + self.n**2) / (2 * start_m**2))
        self._settle()

    def copy(self) -> "GridFilter":
        other = copy.copy(self)
        other.p = self.p.clone()
        return other

    def _settle(self) -> None:
        total = self.p.sum()
        self.p = self.p / total if total > 0 else torch.full_like(self.p, 1 / self.p.numel())

    def move(self) -> None:
        self.p = _blur(self.p, DRIFT_M / self.cell)
        self._settle()

    def vote(self, scores: torch.Tensor, center_en, weight: float, sx: float, sy: float) -> None:
        """Multiply in one photo. center_en is the window's center, in meters of drift."""
        likely = (1 - FLOOR) * torch.exp(SHARPNESS * (scores - scores.max()))
        half = scores.shape[0] // 2
        col, row = (self.e - center_en[0]) / (sx * half), -(self.n - center_en[1]) / (sy * half)
        at = torch.stack([col, row], -1)[None]
        inside = F.grid_sample(likely[None, None], at, align_corners=True, padding_mode="zeros")[0, 0]
        self.p = self.p * (inside + FLOOR) ** weight
        self._settle()

    def push(self, de: float, dn: float) -> None:
        """Make the belief wrong on purpose."""
        x, y = round(de / self.cell), round(-dn / self.cell)
        side = self.p.shape[0]
        moved = torch.zeros_like(self.p)
        if abs(x) < side and abs(y) < side:
            moved[max(y, 0) : side + min(y, 0), max(x, 0) : side + min(x, 0)] = self.p[
                max(-y, 0) : side + min(-y, 0), max(-x, 0) : side + min(-x, 0)
            ]
        self.p = moved
        self._settle()

    def widen(self, half_m: float) -> None:
        """Forget the exact place: anywhere within half_m of here is equally likely."""
        e, n = self.mean()
        self.p = ((self.e - e).abs() <= half_m).float() * ((self.n - n).abs() <= half_m).float()
        self._settle()

    def mean(self) -> tuple[float, float]:
        return float((self.p * self.e).sum()), float((self.p * self.n).sum())

    def spread(self) -> float:
        e, n = self.mean()
        return float(torch.sqrt((self.p * ((self.e - e) ** 2 + (self.n - n) ** 2)).sum()))


@dataclass
class Seen:
    """What the matcher saw for one photo, for judges that use plain numbers."""

    scores: torch.Tensor
    east: np.ndarray
    north: np.ndarray
    spread: float


@dataclass
class Row:
    photo: int
    e: float
    n: float
    spread: float
    p: float | None
    answer: str
    half_m: float
    weight: float


@dataclass
class State:
    """Everything the program remembers between two photos."""

    belief: GridFilter
    check: object
    before: np.ndarray | None = None  # where the log was at the last photo used
    lost: bool = False

    def copy(self) -> "State":
        return State(self.belief.copy(), copy.copy(self.check), self.before, self.lost)


def run_flight(flight, judge, check=None, first: int = 0, last: int | None = None, state: State | None = None,
               snapshots: dict | None = None, full_votes: bool = False) -> list[Row]:
    """Fly through the photos in order, using only what a real helicopter would know.

    judge(flight, photo, (e, n), seen) gives the chance that the photo was taken at that place.
    state: carry on from here instead of starting fresh. It is changed along the way.
    snapshots: {photo: None} gets filled with a copy of the state just before that photo.
    full_votes: a simpler filter to compare with, in which old ground counts as much as new.
    """
    refuse_sealed(getattr(flight, "number", None))
    state = state or State(GridFilter(), check)
    belief, check, rows = state.belief, state.check, []
    for i in range(first, len(flight.photos) if last is None else min(last, len(flight.photos))):
        if snapshots is not None and i in snapshots:
            snapshots[i] = state.copy()
        log = np.array([flight.log_e[i], flight.log_n[i]])
        belief.move()
        p, weight, half = None, 0.0, WIDE_M if state.lost else SEARCH_M
        if flight.height[i] >= LOWEST_M:
            weight = 1.0 if state.before is None else new_ground(float(np.hypot(*(log - state.before))), FOOTPRINT * flight.height[i])
            state.before = log
            center = log + belief.mean()
            s = match_photo(flight, i, center, half)
            east, north = places(flight, center, s.shape[0])
            middle = s.shape[0] // 2
            belief.vote(s, (east[middle] - log[0], north[middle] - log[1]), 1.0 if full_votes else vote_weight(weight), flight.sx, flight.sy)
            p = judge(flight, i, tuple(log + belief.mean()), Seen(s, east, north, belief.spread()))
        spread = belief.spread()
        answer = check.update(p, spread, weight)
        here = log + belief.mean()
        rows.append(Row(i, float(here[0]), float(here[1]), spread, p, answer, half, weight))
        if answer == "YES" and not state.lost:
            belief.widen(WIDE_M)
        if answer != "NOT SURE":
            state.lost = answer == "YES"
    return rows

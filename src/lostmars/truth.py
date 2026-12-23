"""Where the helicopter really was, from hand marks where we have them."""
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

NEAR_M, LOST_M = 5, 10
GOOD_GAP_M = 2.0


class MissingMarks(Exception):
    """Some photos haven't been marked yet."""


@dataclass
class Marks:
    spots: dict[tuple[int, int], tuple[float, float]]  # (flight, photo) to meters east, north
    gaps: list[float]  # distance between the two marks of each repeated photo
    cant_tell: int


def load_marks(path: Path, key: dict[str, list[int]]) -> Marks:
    path = Path(path)
    if not path.exists():
        raise MissingMarks(f"no marks at {path}")
    marks = {m["id"]: m for m in json.loads(path.read_text(encoding="utf8"))}
    missing = [i for i in key if i not in marks]
    if missing:
        raise MissingMarks(f"{len(missing)} photos not marked: {', '.join(missing)}")
    seen: dict[tuple[int, int], list[tuple[float, float]]] = {}
    cant_tell = 0
    for name, (flight, photo) in key.items():
        m = marks[name]
        if m["status"] == "ok":
            seen.setdefault((flight, photo), []).append((m["e"], m["n"]))
        else:
            cant_tell += 1
    gaps = [float(np.hypot(*np.subtract(*two))) for two in seen.values() if len(two) == 2]
    spots = {k: tuple(float(v) for v in np.mean(v, axis=0)) for k, v in seen.items()}
    return Marks(spots, gaps, cant_tell)


def repeat_gap(marks: Marks) -> float:
    return float(np.median(marks.gaps))


def lines(gap: float) -> tuple[float, float]:
    """The "near" and "lost" distances. Both grow if the marks themselves are rough."""
    if gap <= GOOD_GAP_M:
        return NEAR_M, LOST_M
    return 2.5 * gap, max(LOST_M, 4 * gap)


def truth(flight, marks: Marks | None) -> tuple[np.ndarray, np.ndarray, str]:
    """NASA's path, moved to pass through the hand marks when the flight has any."""
    mine = sorted((photo, spot) for (f, photo), spot in marks.spots.items() if f == flight.number) if marks else []
    if not mine:
        return flight.path_e, flight.path_n, "NASA's path"
    at = np.array([photo for photo, _ in mine])
    e, n = np.array([spot for _, spot in mine]).T
    shift_e = np.interp(flight.t, flight.t[at], e - flight.path_e[at])
    shift_n = np.interp(flight.t, flight.t[at], n - flight.path_n[at])
    return flight.path_e + shift_e, flight.path_n + shift_n, "corrected path"

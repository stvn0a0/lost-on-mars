"""Turn NASA's labels and flight path into one clean Flight object.

Positions are meters east and north of takeoff. The log is what the helicopter
believed. The path is NASA's later, corrected estimate.
"""
import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .fetch import check_complete
from .flights import require_open

SWAPPED = {12: 13, 13: 12}  # NASA's path file has these two the wrong way round
LAST_TIMED_FLIGHT = 17  # up to here NASA's path has a point 30 times a second

MARS_RADIUS = 3396190.0
METERS_PER_DEGREE = np.radians(1) * MARS_RADIUS
LON_ORIGIN, LAT_ORIGIN = 4577366.0, 1106618.0  # top left corner of the orbital map
MAP_PIXEL = 0.25

# The navigation camera's lens model (C, A, H, V, O, R), the same on every flight.
CAMERA = np.array(
    [
        [0.0, 0.0619, 0.1374],
        [0.00256683, -0.0580188, 0.998312],
        [-0.0176873, -293.879, 310.679],
        [276.142, -15.3003, 248.479],
        [0.00583129, -0.0520831, 0.998626],
        [0.0, 0.001066, -0.000398],
    ]
)


class BrokenLog(Exception):
    """The helicopter's log can't be right for this flight."""


class NothingToLoad(Exception):
    """This flight has no photo with a usable label."""


@dataclass
class Flight:
    number: int
    photos: list[Path]
    t: np.ndarray
    log_e: np.ndarray
    log_n: np.ndarray
    height: np.ndarray
    quat: np.ndarray
    heading: float
    path_e: np.ndarray
    path_n: np.ndarray
    map: np.ndarray
    origin_px: tuple[float, float]
    sx: float
    sy: float
    camera: np.ndarray
    skipped: int


def path_feature(features: list, flight: int) -> dict:
    listed = SWAPPED.get(flight, flight)
    return next(f for f in features if f["properties"]["Flight"] == listed)


def check_log(logged_m: float, path_m: float) -> None:
    if abs(logged_m - path_m) > 0.25 * path_m:
        raise BrokenLog(f"the log says {logged_m:.0f} m flown, NASA's path says {path_m:.0f} m")


def _plain(tag: str) -> str:
    return tag.split("}")[-1]


def read_label(file: Path) -> dict:
    """Position and rotation of each coordinate frame named in a label."""
    frames = {}
    for block in ET.parse(file).getroot().iter():
        if _plain(block.tag) != "Coordinate_Space_Definition":
            continue
        name, spot, turn = None, [], []
        for part in block:
            kind = _plain(part.tag)
            if kind == "Coordinate_Space_Present":
                name = next(x.text for x in part.iter() if _plain(x.tag) == "coordinate_space_frame_type")
            elif kind == "Vector_Origin_Offset":
                spot = [float(x.text) for x in part if _plain(x.tag).endswith("_position")]
            elif kind == "Quaternion_Plus_Direction":
                turn = [float(x.text) for x in part if _plain(x.tag).startswith("q")]
        frames[name] = (spot, turn)
    return frames


def _along(e, n):
    return np.r_[0, np.cumsum(np.hypot(np.diff(e), np.diff(n)))]


def load_flight(number: int, data: Path, why: str = "run") -> Flight:
    require_open(number, why)
    check_complete(number, data)
    data = Path(data)
    home = data / str(number)
    labels = {f.name[:51]: f for f in (home / "labels").glob("*.xml")}
    photos, t, spots, turns, first_heading, skipped = [], [], [], [], None, 0
    for photo in sorted((home / "photos").glob("*.png")):
        label = labels.get(photo.name[:51])
        frames = read_label(label) if label else {}
        if "HELI_M_FRAME" not in frames:
            skipped += 1
            continue
        photos.append(photo)
        t.append(float(photo.name[9:19]) + float(photo.name[20:23]) / 1000)
        spots.append(frames["HELI_M_FRAME"][0])
        turns.append(frames["HELI_M_FRAME"][1])
        if first_heading is None:
            g = frames["HELI_G_FRAME"][1]
            first_heading = 2 * np.arctan2(g[3], g[0])
    if not photos:
        why_not = f"none of its {skipped} photos has a label with the helicopter's position (HELI_M_FRAME)" if skipped else f"no photos in {home / 'photos'}. Run lostmars.fetch first"
        raise NothingToLoad(f"flight {number}: {why_not}")
    t, spots = np.array(t), np.array(spots)
    c, s = np.cos(first_heading), np.sin(first_heading)
    log_n = c * spots[:, 0] - s * spots[:, 1]
    log_e = s * spots[:, 0] + c * spots[:, 1]
    log_n, log_e = log_n - log_n[0], log_e - log_e[0]

    feature = path_feature(json.loads((data / "path.json").read_text(encoding="utf8"))["features"], number)
    line = np.array(feature["geometry"]["coordinates"], float)
    shrink = np.cos(np.radians(line[:, 1].mean()))
    pe = (line[:, 0] - line[0, 0]) * METERS_PER_DEGREE * shrink
    pn = (line[:, 1] - line[0, 1]) * METERS_PER_DEGREE
    flown, listed = _along(log_e, log_n), _along(pe, pn)
    check_log(flown[-1], listed[-1])
    if number <= LAST_TIMED_FLIGHT:
        t0, t1 = float(feature["properties"]["SCLK_START"]), float(feature["properties"]["SCLK_END"])
        at, axis = np.clip((t - t0) / (t1 - t0), 0, 1), np.linspace(0, 1, len(pe))
    else:
        at, axis = flown / flown[-1] * listed[-1], listed

    window = np.load(home / "map.npz")
    x = (np.radians(line[0, 0]) * MARS_RADIUS - LON_ORIGIN) / MAP_PIXEL - window["corner"][0]
    y = (LAT_ORIGIN - np.radians(line[0, 1]) * MARS_RADIUS) / MAP_PIXEL - window["corner"][1]
    return Flight(
        number=number, photos=photos, t=t, log_e=log_e, log_n=log_n, height=-spots[:, 2], quat=np.array(turns),
        heading=float(first_heading), path_e=np.interp(at, axis, pe), path_n=np.interp(at, axis, pn),
        map=window["image"], origin_px=(float(x), float(y)), sx=MAP_PIXEL * float(shrink), sy=MAP_PIXEL,
        camera=CAMERA, skipped=skipped,
    )

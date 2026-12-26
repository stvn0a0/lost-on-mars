"""Download flights from NASA's public servers, slowly and only once.

python -m lostmars.fetch            all open flights
python -m lostmars.fetch 9 25       just these
python -m lostmars.fetch --mark 11  a sealed flight, only to make its marking page
"""
import http.client
import json
import math
import re
import struct
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from .flights import OPEN, SOL, require_open

DATA = Path(__file__).resolve().parents[2] / "data"
FEED = "https://mars.nasa.gov/rss/api/?feed=raw_images&category=ingenuity&feedtype=json&num=1000&page=0&order=sol+desc&sol={sol}"
LABELS = "https://planetarydata.jpl.nasa.gov/img/data/mars2020/mars2020_helicam/data/sol/{sol:05d}/ids/edr/heli/"
PATHS = "https://mars.nasa.gov/mmgis-maps/M20/Layers/json/m20_heli_flight_path.json"
MAP_HOST = "asc-pds-services.s3.us-west-2.amazonaws.com"
MAP_PATH = "/mosaic/mars2020_trn/HiRISE/JEZ_hirise_soc_006_orthoMosaic_25cm_Eqc_latTs0_lon0_first.tif"

NASA_AT_ONCE = 3
AMAZON_AT_ONCE = 8
TRIES = 7
MARGIN_M = 250
MARS_RADIUS = 3396190.0
MAP_ROWS = 85952


def http_get(url: str, wait=time.sleep) -> bytes:
    """Get a whole file. Wait longer and longer when the server says "too many requests"."""
    error = None
    for k in range(TRIES):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=40) as reply:
                body = reply.read()
                size = reply.headers.get("Content-Length")
            if size is not None and int(size) != len(body):
                raise IOError(f"got {len(body)} of {size} bytes")
            return body
        except urllib.error.HTTPError as e:
            error = e
            wait(3 * 2**k if e.code == 429 else 2)
        except (OSError, http.client.HTTPException) as e:
            error = e
            wait(2)
    raise IOError(f"gave up on {url}: {error}")


def fetch_file(url: str, dest: Path, get=http_get) -> bool:
    """True when the file is there. A half-finished download never gets the final name."""
    dest = Path(dest)
    if dest.exists():
        return True
    try:
        body = get(url)
    except IOError as e:
        print("  ", e, flush=True)
        return False
    part = dest.with_name(dest.name + ".part")
    part.write_bytes(body)
    part.replace(dest)
    return True


def photo_key(name: str) -> str:
    """The part of a file name that a photo and its label share."""
    return name[:51]


class IncompleteFlight(IOError):
    """Some of a flight's files didn't arrive. Without them the wrong photos would be scored."""


def flight_files(flight: int, home: Path) -> list[tuple[str, Path]]:
    """Where each photo and label comes from and goes to. A photo whose label NASA doesn't list comes alone."""
    images = json.loads((home / "feed.json").read_text(encoding="utf8"))["images"]
    photos = {i["imageid"]: i["image_files"]["full_res"] for i in images if i["imageid"].startswith("HNM")}
    index = LABELS.format(sol=SOL[flight])
    names = re.findall(r"HNM_[0-9A-Za-z_]*ECM[0-9A-Za-z_]*\.xml", (home / "index.html").read_text(encoding="utf8"))
    labels = {}
    for name in sorted(set(names)):
        labels.setdefault(photo_key(name), name)

    jobs = []
    for key in sorted(photos):
        jobs.append((photos[key], home / "photos" / f"{key}.png"))
        if photo_key(key) in labels:
            jobs.append((index + labels[photo_key(key)], home / "labels" / labels[photo_key(key)]))
    return jobs


def check_complete(flight: int, data: Path = DATA) -> None:
    """Refuses a flight whose download stopped or failed partway. A folder without NASA's lists is taken as it is."""
    home = Path(data) / str(flight)
    if not ((home / "feed.json").exists() and (home / "index.html").exists()):
        return
    missing = [file.name for _, file in flight_files(flight, home) if not file.exists()]
    if missing:
        more = f" and {len(missing) - 3} more" if len(missing) > 3 else ""
        raise IncompleteFlight(f"flight {flight}: not downloaded: {', '.join(missing[:3])}{more}. Run lostmars.fetch again")


def fetch_flight(flight: int, data: Path = DATA, why: str = "run") -> None:
    require_open(flight, why)
    sol, home = SOL[flight], Path(data) / str(flight)
    for sub in ("photos", "labels"):
        (home / sub).mkdir(parents=True, exist_ok=True)
    if not (fetch_file(FEED.format(sol=sol), home / "feed.json") and fetch_file(LABELS.format(sol=sol), home / "index.html")):
        raise IOError(f"flight {flight}: could not get the file lists")

    def polite(job):
        new = not job[1].exists()
        ok = fetch_file(*job)
        if new:
            time.sleep(0.25)
        return ok

    with ThreadPoolExecutor(NASA_AT_ONCE) as pool:
        ok = list(pool.map(polite, flight_files(flight, home)))
    count = lambda sub: len(list((home / sub).iterdir()))
    print(f"flight {flight}: {count('photos')} photos, {count('labels')} labels, {ok.count(False)} missing", flush=True)
    check_complete(flight, data)


class MapFile:
    """NASA's 7 GB orbital map. Reads only the rows we need."""

    def __init__(self, header: bytes):
        self.pixel = struct.unpack("<3d", header[1031796:1031820])
        self.tie = struct.unpack("<6d", header[1031820:1031868])
        self.offsets = struct.unpack(f"<{MAP_ROWS}Q", header[344180 : 344180 + 8 * MAP_ROWS])
        self.local = threading.local()

    def pixel_of(self, lon: float, lat: float) -> tuple[float, float]:
        x = (math.radians(lon) * MARS_RADIUS - self.tie[3]) / self.pixel[0] + self.tie[0]
        y = (self.tie[4] - math.radians(lat) * MARS_RADIUS) / self.pixel[1] + self.tie[1]
        return x, y

    def read(self, start: int, end: int) -> bytes:
        for _ in range(TRIES):
            try:
                if not hasattr(self.local, "link"):
                    self.local.link = http.client.HTTPSConnection(MAP_HOST, timeout=15)
                self.local.link.request("GET", MAP_PATH, headers={"Range": f"bytes={start}-{end - 1}"})
                reply = self.local.link.getresponse()
                body = reply.read()
                if reply.status == 206 and len(body) == end - start:
                    return body
            except (OSError, http.client.HTTPException):
                pass
            self.local.__dict__.pop("link", None)
        raise IOError("the map server kept failing")

    def window(self, x0: int, y0: int, x1: int, y1: int) -> np.ndarray:
        def row(y):
            return np.frombuffer(self.read(self.offsets[y] + x0, self.offsets[y] + x1), np.uint8)

        with ThreadPoolExecutor(AMAZON_AT_ONCE) as pool:
            return np.stack(list(pool.map(row, range(y0, y1))))


def fetch_map(flight: int, data: Path = DATA, why: str = "run") -> None:
    """Save the piece of map around a flight, with 250 m to spare on each side."""
    from .track import path_feature

    require_open(flight, why)
    data = Path(data)
    dest = data / str(flight) / "map.npz"
    if dest.exists():
        return
    if not fetch_file(PATHS, data / "path.json"):
        raise IOError("could not get NASA's flight paths")
    header = data / "map_header.bin"
    if not header.exists():
        reader = MapFile.__new__(MapFile)
        reader.local = threading.local()
        header.write_bytes(reader.read(0, 1 << 20))
    big = MapFile(header.read_bytes())
    features = json.loads((data / "path.json").read_text(encoding="utf8"))["features"]
    line = np.array(path_feature(features, flight)["geometry"]["coordinates"], float)
    px = np.array([big.pixel_of(lon, lat) for lon, lat in line[:, :2]])
    margin = int(MARGIN_M / 0.25)
    x0, y0 = px.min(0).astype(int) - margin
    x1, y1 = px.max(0).astype(int) + margin
    image = big.window(int(x0), int(y0), int(x1), int(y1))
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name("map.part.npz")
    np.savez(part, image=image, corner=np.array([x0, y0]))
    part.replace(dest)
    print(f"flight {flight}: map {image.shape[1]} x {image.shape[0]} pixels", flush=True)


def main(args: list[str]) -> None:
    """One failed flight or map doesn't stop the others, but the command ends with an error."""
    why = "mark" if "--mark" in args else "run"
    wanted = [int(a) for a in args if a != "--mark"] or OPEN
    failed = []
    with ThreadPoolExecutor(1) as amazon:  # a different server, so maps come at the same time as photos
        maps = {f: amazon.submit(fetch_map, f, why=why) for f in wanted}
        for f in wanted:
            try:
                fetch_flight(f, why=why)
            except IOError as e:
                failed.append(str(e))
    for f, got in maps.items():
        try:
            got.result()
        except IOError as e:
            failed.append(f"flight {f}: {e}")
    if failed:
        raise SystemExit("\n  ".join(["Not everything was downloaded:", *failed]))


if __name__ == "__main__":
    main(sys.argv[1:])

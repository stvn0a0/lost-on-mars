"""Turn a flight into a few small files a web page can load.

python -m lostmars.pack 85        all open flights, pictures at JPEG quality 85
"""
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from .fetch import DATA
from .flights import OPEN
from .net import MatchNet
from .track import Flight, load_flight
from .truth import load_marks, truth

QUALITY = 85
MARKS, KEY = "marks-open-2.json", "key-open-2.json"


def jpeg(grey: np.ndarray, quality: int) -> bytes:
    out = io.BytesIO()
    Image.fromarray(grey).convert("L").save(out, "JPEG", quality=quality, optimize=True)
    return out.getvalue()


def _kept(net: MatchNet):
    """Every number the network needs, always in the same order. BatchNorm's step counters aren't needed."""
    return [(k, v) for k, v in net.state_dict().items() if not k.endswith("num_batches_tracked")]


def write_weights(net: MatchNet, file: Path) -> None:
    flat = torch.cat([v.detach().cpu().float().ravel() for _, v in _kept(net)]).numpy().astype("<f4")
    Path(file).write_bytes(struct.pack("<I", len(flat)) + flat.tobytes())


def read_weights(file: Path) -> MatchNet:
    raw, net, at = Path(file).read_bytes(), MatchNet(), 0
    flat = np.frombuffer(raw, "<f4", offset=4)
    assert len(flat) == struct.unpack("<I", raw[:4])[0]
    state = net.state_dict()
    for k, v in _kept(net):
        state[k] = torch.tensor(flat[at : at + v.numel()].reshape(v.shape))
        at += v.numel()
    assert at == len(flat)
    net.load_state_dict(state)
    return net.eval()


def pack_flight(number: int, data: Path, out: Path, net: MatchNet, quality: int = QUALITY,
                marks: str = MARKS, key: str = KEY) -> Path:
    data, home = Path(data), Path(out) / str(number)
    flight: Flight = load_flight(number, data)
    known = load_marks(data / marks, json.loads((data / key).read_text())) if (data / marks).exists() else None
    true_e, true_n, checked_by = truth(flight, known)
    home.mkdir(parents=True, exist_ok=True)
    r = lambda x, d=4: round(float(x), d)
    photos, blobs, at = [], [], 0
    for i, file in enumerate(flight.photos):
        blob = jpeg(np.asarray(Image.open(file).convert("L")), quality)
        photos.append(dict(offset=at, size=len(blob), t=r(flight.t[i] - flight.t[0], 2), quat=[r(q, 7) for q in flight.quat[i]],
                           height=r(flight.height[i]), logE=r(flight.log_e[i]), logN=r(flight.log_n[i]), trueE=r(true_e[i], 2), trueN=r(true_n[i], 2)))
        blobs.append(blob)
        at += len(blob)
    h, w = flight.map.shape
    camera = [[float(x) for x in np.ravel(v)] for v in flight.camera]
    meta = dict(flight=number, checkedBy=checked_by, origin=[float(x) for x in flight.origin_px], sx=float(flight.sx), sy=float(flight.sy),
                heading=float(flight.heading), camera=camera, map=dict(w=w, h=h), photos=photos)
    (home / "photos.bin").write_bytes(b"".join(blobs))
    (home / "map.jpg").write_bytes(jpeg(flight.map, quality))
    write_weights(net, home / "net.bin")
    (home / "meta.json").write_text(json.dumps(meta, separators=(",", ":")))
    return home


def unseen_net(number: int, data: Path = DATA) -> MatchNet:
    """The Part 1 network that never saw this flight."""
    net = MatchNet()
    net.load_state_dict(torch.load(Path(data) / "round1" / f"net-{number}.pt", weights_only=True, map_location="cpu"))
    return net.eval()


if __name__ == "__main__":
    quality = int(sys.argv[1]) if len(sys.argv) > 1 else QUALITY
    for f in OPEN:
        home = pack_flight(f, DATA, DATA / "packed", unseen_net(f), quality)
        print(f"flight {f}: {sum(p.stat().st_size for p in home.iterdir() if p.suffix != '.raw') / 1e6:.1f} MB", flush=True)

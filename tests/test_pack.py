import json

import numpy as np
import pytest
import torch
from conftest import needs_data

from lostmars import pack, reference
from lostmars.fetch import DATA
from lostmars.net import MatchNet, predict


@pytest.fixture(scope="module")
def home(tmp_path_factory):
    out = tmp_path_factory.mktemp("packed")
    net = MatchNet().eval()
    pack.pack_flight(27, DATA, out, net, quality=85)
    return out / "27", net


@needs_data
def test_photos_lie_back_to_back(home):
    folder, _ = home
    meta = json.loads((folder / "meta.json").read_text())
    at = 0
    for p in meta["photos"]:
        assert p["offset"] == at
        at += p["size"]
    assert at == (folder / "photos.bin").stat().st_size and len(meta["photos"]) == 181
    assert sum(f.stat().st_size for f in folder.iterdir()) < 10e6


@needs_data
def test_nothing_private_in_the_web_files(home):
    text = (home[0] / "meta.json").read_text().lower()
    assert set(json.loads(text)) == {"flight", "checkedby", "origin", "sx", "sy", "heading", "camera", "map", "photos"}
    assert "users" not in text and ".png" not in text


@needs_data
def test_weights_read_back_give_the_same_answers(home):
    folder, net = home
    x = torch.randn(16, 3, 64, 64, device=next(net.parameters()).device)
    same = pack.read_weights(folder / "net.bin").to(x.device)
    assert torch.allclose(predict(net, x), predict(same, x), atol=1e-6)


@needs_data
def test_a_packed_flight_loads_like_the_original(home):
    from lostmars.match import load_photo
    from lostmars.track import load_flight

    flight, first = reference.packed_flight(home[0]), load_flight(27, DATA)
    assert flight.map.shape == first.map.shape and np.abs(flight.map.astype(float) - first.map).mean() < 4
    assert np.allclose(flight.log_e, first.log_e, atol=1e-4) and np.allclose(flight.quat, first.quat, atol=1e-6)
    a, b = load_photo(flight.photos[80]), load_photo(first.photos[80])
    assert a.shape == b.shape and float((a - b).abs().mean()) < 4
    assert torch.equal(a, load_photo(flight.photos[80]))  # can be read again


def test_the_two_runs_are_compared_by_the_rule():
    row = lambda e, answer: dict(photo=0, e=e, n=0.0, p=0.5, answer=answer)
    a = dict(rows=[row(0.0, "NO")] * 100, pushes=[])
    b = dict(rows=[row(0.5, "NO")] * 95 + [row(3.0, "NO")] * 5, pushes=[])
    assert reference.share_within(a, b, 1.0) == pytest.approx(0.95)

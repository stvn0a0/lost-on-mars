import io
import urllib.error

import pytest

from lostmars import fetch
from lostmars.fetch import fetch_file, fetch_flight, http_get
from lostmars.flights import SealedFlight


def test_no_second_download(tmp_path):
    calls = []
    get = lambda url: calls.append(url) or b"abc"
    assert fetch_file("u", tmp_path / "a", get) and fetch_file("u", tmp_path / "a", get)
    assert calls == ["u"]
    assert (tmp_path / "a").read_bytes() == b"abc"


def test_cut_off_download_leaves_nothing_behind(tmp_path):
    def get(url):
        raise IOError("cut off")

    assert fetch_file("u", tmp_path / "a", get) is False
    assert list(tmp_path.iterdir()) == []


def test_fetch_flight_refuses_sealed(tmp_path):
    with pytest.raises(SealedFlight):
        fetch_flight(11, tmp_path)


class Reply(io.BytesIO):
    def __init__(self, body, length):
        super().__init__(body)
        self.headers = {"Content-Length": str(length)}


def test_short_reply_is_tried_again(monkeypatch):
    replies = [Reply(b"ab", 5), Reply(b"abcde", 5)]
    monkeypatch.setattr(fetch.urllib.request, "urlopen", lambda *a, **k: replies.pop(0))
    assert http_get("http://x", wait=lambda s: None) == b"abcde"


def test_backs_off_when_told_to_slow_down(monkeypatch):
    waits, left = [], [1, 1, 1]

    def urlopen(*a, **k):
        if left:
            left.pop()
            raise urllib.error.HTTPError("http://x", 429, "slow down", {}, None)
        return Reply(b"ok", 2)

    monkeypatch.setattr(fetch.urllib.request, "urlopen", urlopen)
    assert http_get("http://x", wait=waits.append) == b"ok"
    assert waits[:3] == [3, 6, 12]


def test_a_failed_map_fails_the_command_and_the_rest_still_arrives(monkeypatch):
    photos, maps = [], []

    def fetch_map(flight, why):
        if flight == 9:
            raise IOError("the map server kept failing")
        maps.append(flight)

    monkeypatch.setattr(fetch, "fetch_map", fetch_map)
    monkeypatch.setattr(fetch, "fetch_flight", lambda flight, why: photos.append(flight))
    with pytest.raises(SystemExit) as stop:
        fetch.main(["9", "10"])
    assert stop.value.code not in (None, 0) and "flight 9: the map server kept failing" in str(stop.value.code)
    assert photos == [9, 10] and maps == [10]


def test_failed_photos_do_not_stop_the_next_flight(monkeypatch):
    photos, maps = [], []

    def fetch_flight(flight, why):
        if flight == 9:
            raise IOError("flight 9: could not get the file lists")
        photos.append(flight)

    monkeypatch.setattr(fetch, "fetch_flight", fetch_flight)
    monkeypatch.setattr(fetch, "fetch_map", lambda flight, why: maps.append(flight))
    with pytest.raises(SystemExit, match="flight 9: could not get the file lists"):
        fetch.main(["9", "10"])
    assert photos == [10] and maps == [9, 10]


def test_the_command_ends_well_when_everything_arrives(monkeypatch):
    asked = []
    monkeypatch.setattr(fetch, "fetch_flight", lambda flight, why: asked.append((flight, why)))
    monkeypatch.setattr(fetch, "fetch_map", lambda flight, why: asked.append((flight, why)))
    fetch.main(["--mark", "9"])
    assert asked == [(9, "mark"), (9, "mark")]


def test_a_map_can_arrive_before_the_photos(tmp_path, monkeypatch):
    import json

    import numpy as np

    from lostmars import fetch

    line = {"properties": {"Flight": 9}, "geometry": {"coordinates": [[77.4, 18.4], [77.401, 18.401]]}}
    (tmp_path / "path.json").write_text(json.dumps({"features": [line]}))
    (tmp_path / "map_header.bin").write_bytes(b"")

    class SmallMap:
        def __init__(self, header): pass
        def pixel_of(self, lon, lat): return 2000.0, 2000.0
        def window(self, x0, y0, x1, y1): return np.zeros((4, 4), np.uint8)

    monkeypatch.setattr(fetch, "MapFile", SmallMap)
    fetch.fetch_map(9, tmp_path)
    assert (tmp_path / "9" / "map.npz").exists()

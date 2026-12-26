import io
import urllib.error

import pytest

from lostmars import fetch, flights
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


def test_fetch_flight_refuses_sealed(tmp_path, monkeypatch):
    monkeypatch.setattr(flights, "is_final", lambda: False)  # otherwise the tag "final" allows it, and this downloads the flight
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


@pytest.fixture
def small_nasa(tmp_path, small_flight_folder, monkeypatch):
    """A server on this computer with a made-up flight 9. Files named in `broken` can't be downloaded.
    start(photos, labels) gives a folder to download into, with NASA's path and the map already there."""
    import json
    import shutil
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    broken, files = set(), {}

    class Answer(BaseHTTPRequestHandler):
        def do_GET(self):
            name = self.path.rsplit("/", 1)[-1]
            body = files[name] if name in files and name not in broken else None
            self.send_response(500 if body is None else 200)
            self.send_header("Content-Length", str(len(body or b"")))
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *a):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Answer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    at = f"http://127.0.0.1:{server.server_address[1]}/"
    monkeypatch.setattr(fetch, "FEED", at + "feed")
    monkeypatch.setattr(fetch, "LABELS", at + "labels/")
    monkeypatch.setattr(fetch.http_get, "__defaults__", (lambda s: None,))  # no waiting between tries
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)

    def start(photos, labels):
        there, here = small_flight_folder(photos, labels), tmp_path / "here"
        files.update({f.name: f.read_bytes() for sub in ("photos", "labels") for f in (there / "9" / sub).iterdir()})
        images = [{"imageid": n[:-4], "image_files": {"full_res": at + n}} for n in files if n.endswith(".png")]
        names = " ".join(n for n in files if n.endswith(".xml"))
        files["feed"], files[""] = json.dumps({"images": images}).encode(), names.encode()
        (here / "9").mkdir(parents=True)
        shutil.copy(there / "path.json", here)
        shutil.copy(there / "9" / "map.npz", here / "9")
        return here

    yield start, broken
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("kind", ["photos", "labels"])
def test_a_failed_download_blocks_the_flight_until_a_retry_works(small_nasa, tmp_path, kind):
    from lostmars.track import load_flight

    start, broken = small_nasa
    here = start(photos=4, labels=4)
    lost = sorted((tmp_path / "9" / kind).iterdir())[2].name
    broken.add(lost)
    with pytest.raises(IOError, match=lost):
        fetch.fetch_flight(9, here)
    with pytest.raises(IOError, match=lost):
        load_flight(9, here)
    broken.clear()
    fetch.fetch_flight(9, here)
    flight = load_flight(9, here)
    assert len(flight.photos) == 4 and flight.skipped == 0


def test_a_label_nasa_does_not_list_is_not_a_failed_download(small_nasa):
    from lostmars.track import load_flight

    start, _ = small_nasa
    here = start(photos=4, labels=3)
    fetch.fetch_flight(9, here)
    flight = load_flight(9, here)
    assert len(flight.photos) == 3 and flight.skipped == 1

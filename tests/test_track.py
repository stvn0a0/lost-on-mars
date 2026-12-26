import numpy as np
import pytest
from conftest import needs_data

from lostmars.fetch import DATA
from lostmars.track import BrokenLog, NothingToLoad, check_log, load_flight, path_feature


def test_flights_12_and_13_are_swapped_back():
    fs = [
        {"properties": {"Flight": 12, "Sol": 174, "SCLK_START": 684072284.1}},
        {"properties": {"Flight": 13, "Sol": 193, "SCLK_START": 682390500.0}},
        {"properties": {"Flight": 9, "Sol": 133, "SCLK_START": 678747600.0}},
    ]
    assert path_feature(fs, 12)["properties"]["SCLK_START"] == 682390500.0
    assert path_feature(fs, 13)["properties"]["SCLK_START"] == 684072284.1
    assert path_feature(fs, 9)["properties"]["Sol"] == 133


def test_frozen_log_is_refused():
    check_log(453.2, 469.3)
    with pytest.raises(BrokenLog):
        check_log(897.2, 185.0)  # flight 29


def test_photo_without_label_is_skipped_and_counted(small_flight_folder):
    f = load_flight(9, small_flight_folder(photos=5, labels=4))
    assert len(f.photos) == 4 and f.skipped == 1


@pytest.mark.parametrize("photos", [0, 3])
def test_a_flight_with_nothing_to_load_says_what_is_missing(small_flight_folder, photos):
    home = small_flight_folder(photos=photos, labels=1 if photos else 0)
    for label in (home / "9" / "labels").iterdir():
        label.write_text(label.read_text().replace("HELI_M_FRAME", "OTHER_FRAME"))
    with pytest.raises(NothingToLoad, match="flight 9.*label" if photos else "flight 9.*no photos"):
        load_flight(9, home)


def test_log_and_path_are_meters_east_and_north(small_flight_folder):
    f = load_flight(9, small_flight_folder(photos=4, labels=4))
    assert np.allclose(f.log_e, [0, 10, 20, 30]) and np.allclose(f.log_n, 0, atol=1e-6)
    assert np.allclose(f.path_e, [0, 10, 20, 30], atol=0.3) and np.allclose(f.path_n, 0, atol=0.01)
    assert np.allclose(f.height, 10)
    assert abs(f.origin_px[0] - 200.5) <= 1 and abs(f.origin_px[1] - 300.5) <= 1


def test_loading_refuses_a_log_that_disagrees_with_the_path(small_flight_folder):
    with pytest.raises(BrokenLog):
        load_flight(9, small_flight_folder(photos=5, labels=5, log_step=1.0))


@needs_data
@pytest.mark.parametrize("n,logged", [(10, 238.7), (12, 453.2), (26, 369.6)])
def test_logged_distance_matches_quick_check(n, logged):
    f = load_flight(n, DATA)
    assert abs(np.hypot(np.diff(f.log_e), np.diff(f.log_n)).sum() - logged) < 5

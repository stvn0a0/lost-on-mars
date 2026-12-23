from lostmars.track import path_feature


def test_flights_12_and_13_are_swapped_back():
    fs = [
        {"properties": {"Flight": 12, "Sol": 174, "SCLK_START": 684072284.1}},
        {"properties": {"Flight": 13, "Sol": 193, "SCLK_START": 682390500.0}},
        {"properties": {"Flight": 9, "Sol": 133, "SCLK_START": 678747600.0}},
    ]
    assert path_feature(fs, 12)["properties"]["SCLK_START"] == 682390500.0
    assert path_feature(fs, 13)["properties"]["SCLK_START"] == 684072284.1
    assert path_feature(fs, 9)["properties"]["Sol"] == 133

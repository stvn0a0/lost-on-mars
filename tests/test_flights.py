import pytest

from lostmars import flights
from lostmars.flights import MARKED, OPEN, SEALED, SOL, SealedFlight, refuse_sealed, require_open


def test_sealed_flights_are_refused(monkeypatch):
    monkeypatch.setattr(flights, "is_final", lambda: False)
    for f in (11, 15, 21, 28):
        with pytest.raises(SealedFlight):
            require_open(f)
    for f in OPEN:
        require_open(f)
    assert not set(OPEN) & set(SEALED) and set(MARKED) <= set(OPEN)


def test_unknown_flight_is_refused():
    with pytest.raises(ValueError):
        require_open(6)


def test_every_open_flight_has_a_sol():
    assert set(OPEN) <= set(SOL) and SOL[12] == 174 and SOL[13] == 193


def test_sealed_flights_open_only_for_marking(monkeypatch):
    monkeypatch.setattr(flights, "is_final", lambda: False)
    for f in SEALED:
        require_open(f, why="mark")
        with pytest.raises(SealedFlight):
            require_open(f)
        with pytest.raises(SealedFlight):
            refuse_sealed(f)
        assert f in SOL


def test_the_final_tag_unseals(monkeypatch):
    monkeypatch.setattr(flights, "is_final", lambda: True)
    require_open(11)
    refuse_sealed(11)


def test_running_the_program_on_a_sealed_flight_is_refused(monkeypatch):
    from types import SimpleNamespace

    from lostmars.gridfilter import run_flight
    from lostmars.match import match_photo, prepared
    from lostmars.net import patches

    monkeypatch.setattr(flights, "is_final", lambda: False)
    loaded_for_marking = SimpleNamespace(number=11, photos=[], origin_px=(0, 0), sx=0.25, sy=0.25)
    for use in (lambda f: run_flight(f, judge=None), lambda f: match_photo(f, 0, (0, 0), 5), lambda f: prepared(f, 0), lambda f: patches(f, 0, (0, 0))):
        with pytest.raises(SealedFlight):
            use(loaded_for_marking)

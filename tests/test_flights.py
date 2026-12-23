import pytest

from lostmars.flights import MARKED, OPEN, SEALED, SOL, SealedFlight, require_open


def test_sealed_flights_are_refused():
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

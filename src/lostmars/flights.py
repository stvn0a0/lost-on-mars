"""Which flights we use, and which stay sealed until the final test."""

OPEN = (9, 10, 12, 13, 17, 18, 20, 23, 25, 26, 27)
SEALED = (11, 15, 21, 28)
MARKED = (9, 12, 25, 26, 27)  # the open flights Steven marks by hand

# Mars day each flight happened on
SOL = {9: 133, 10: 152, 12: 174, 13: 193, 17: 282, 18: 292, 20: 362, 23: 388, 25: 403, 26: 414, 27: 418}


class SealedFlight(Exception):
    """This flight is kept for the final test and must not be touched yet."""


def require_open(flight: int) -> None:
    if flight in SEALED:
        raise SealedFlight(f"flight {flight} is sealed until the final test")
    if flight not in OPEN:
        raise ValueError(f"flight {flight} is not used in this project")

"""Which flights we use, and which stay sealed until the final test."""
import functools
import subprocess
from pathlib import Path

OPEN = (9, 10, 12, 13, 17, 18, 20, 23, 25, 26, 27)
SEALED = (11, 15, 21, 28)
MARKED = (9, 12, 25, 26, 27)  # the open flights Steven marks by hand

# Mars day each flight happened on
SOL = {9: 133, 10: 152, 12: 174, 13: 193, 17: 282, 18: 292, 20: 362, 23: 388, 25: 403, 26: 414, 27: 418,
       11: 163, 15: 254, 21: 375, 28: 423}


class SealedFlight(Exception):
    """This flight is kept for the final test and must not be touched yet."""


@functools.cache
def is_final() -> bool:
    """The code is frozen for the final test once the git tag "final" exists."""
    here = Path(__file__).resolve().parent
    found = subprocess.run(["git", "tag", "--list", "final"], cwd=here, capture_output=True, text=True)
    return found.stdout.strip() == "final"


def refuse_sealed(flight: int | None) -> None:
    """Called wherever the program would produce an answer."""
    if flight in SEALED and not is_final():
        raise SealedFlight(f"flight {flight} is sealed until the final test")


def require_open(flight: int, why: str = "run") -> None:
    """why="mark": only to make the marking page, which shows no answers."""
    if why != "mark":
        refuse_sealed(flight)
    if flight in SEALED:
        return
    if flight not in OPEN:
        raise ValueError(f"flight {flight} is not used in this project")

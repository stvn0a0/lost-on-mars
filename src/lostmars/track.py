"""Turn NASA's labels and flight path into one clean Flight object."""

SWAPPED = {12: 13, 13: 12}  # NASA's path file has these two the wrong way round


def path_feature(features: list, flight: int) -> dict:
    listed = SWAPPED.get(flight, flight)
    return next(f for f in features if f["properties"]["Flight"] == listed)

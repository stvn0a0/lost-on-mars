"""Am I lost? Turns the last few photos' evidence into YES, NO or NOT SURE."""

MEMORY = 1.0  # photos' worth of completely new ground to remember, about 5 photos in normal flight
LEAST = 0.1  # a photo of old ground still counts this much, or hovering would never change the answer


class LostCheck:
    def __init__(self, no_at: float, yes_at: float, max_spread: float):
        self.no_at, self.yes_at, self.max_spread = no_at, yes_at, max_spread
        self.average, self.weight = 0.5, 0.0

    def update(self, p: float | None, spread: float, weight: float) -> str:
        """p: chance that this photo and the map at our position show the same place. None: no usable photo."""
        if p is None:
            return "NOT SURE"
        w = max(weight, LEAST)
        self.average = (self.average * self.weight + p * w) / (self.weight + w)
        self.weight = min(self.weight + w, MEMORY)
        if self.average <= self.yes_at:
            return "YES"
        if self.average >= self.no_at and spread <= self.max_spread:
            return "NO"
        return "NOT SURE"

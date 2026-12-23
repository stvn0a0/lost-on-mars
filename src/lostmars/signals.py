"""The simple signals the network has to beat. For all of them, higher means more trustworthy."""
import torch

SAME_PLACE_M = 5.0


def simple_signals(scores: torch.Tensor, height: float, spread: float, sx: float = 0.25, sy: float = 0.25) -> dict[str, float]:
    row, col = divmod(int(scores.argmax()), scores.shape[1])
    y = (torch.arange(scores.shape[0], device=scores.device) - row) * sy
    x = (torch.arange(scores.shape[1], device=scores.device) - col) * sx
    elsewhere = (y[:, None] ** 2 + x[None] ** 2) >= SAME_PLACE_M**2
    best = float(scores[row, col])
    return {"match": best, "margin": best - float(scores[elsewhere].max()), "spread": -float(spread), "height": float(height)}

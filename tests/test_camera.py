import numpy as np
import torch

from lostmars.camera import DEV, flatten, project
from lostmars.track import CAMERA

TILT = np.radians(5)
QUAT = np.array([np.cos(TILT / 2), 0, np.sin(TILT / 2), 0])  # nose up by 5 degrees
UPRIGHT = np.array([1.0, 0, 0, 0])


def pattern(e, n):
    return ((torch.floor(e / 2) + torch.floor(n / 2)) % 2) * 100 + 50 + 40 * (e > 3) * (n > 3)


def render(height, turn):
    """Photograph the painted ground by throwing 25 million ground points at the camera."""
    g = torch.arange(-25, 25, 0.01, device=DEV)
    total, count = torch.zeros(480 * 640, device=DEV), torch.zeros(480 * 640, device=DEV)
    for n in g.split(500):
        nn, ee = torch.meshgrid(n, g, indexing="ij")
        ground = torch.stack([nn, ee, torch.full_like(nn, height)], -1)  # x north, y east, z down
        col, row, angle = project(ground @ turn, CAMERA)
        c, r = col.round().long(), row.round().long()
        ok = (c >= 0) & (c < 640) & (r >= 0) & (r < 480) & (angle < 1.1)
        spot = (r * 640 + c)[ok]
        total.index_add_(0, spot, pattern(ee, nn)[ok])
        count.index_add_(0, spot, torch.ones_like(spot, dtype=torch.float32))
    return (total / count.clamp(min=1)).view(480, 640)


def corr(a, b):
    return float(torch.corrcoef(torch.stack([a, b]))[0, 1])


def test_axis_lands_near_the_middle_of_the_photo():
    col, row, angle = project(torch.tensor([[0.0058, -0.0521, 0.9986]], device=DEV), CAMERA)
    assert abs(float(col) - 320) < 40 and abs(float(row) - 240) < 40 and float(angle) < 0.01


def test_flatten_recovers_a_known_pattern():
    c, s = np.cos(TILT), np.sin(TILT)
    turn = torch.tensor([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=torch.float32, device=DEV)
    flat, mask = flatten(render(10.0, turn), QUAT, 10.0, 0.0, 0.25, 0.25)
    m = (torch.arange(144, device=DEV) + 0.5 - 72) * 0.25
    n, e = torch.meshgrid(-m, m, indexing="ij")
    assert mask.sum() > 5000
    assert corr(flat[mask > 0], pattern(e, n)[mask > 0]) > 0.9


def test_heading_turns_the_picture():
    photo = render(10.0, torch.eye(3, device=DEV))
    north, m1 = flatten(photo, UPRIGHT, 10.0, 0.0, 0.25, 0.25)
    turned, m2 = flatten(photo, UPRIGHT, 10.0, np.pi / 2, 0.25, 0.25)
    both = (torch.rot90(m1, -1) > 0) & (m2 > 0)  # heading east: what was up now points right
    assert corr(torch.rot90(north, -1)[both], turned[both]) > 0.95

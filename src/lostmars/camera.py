"""The helicopter's wide-angle lens, and turning its bent photo into a flat piece of map."""
import functools

import numpy as np
import torch
import torch.nn.functional as F

from .track import CAMERA

DEV = "cuda" if torch.cuda.is_available() else "cpu"
WIDTH, HEIGHT = 640, 480
FINE = 3  # samples per map pixel in each direction
WIDEST = 1.05  # radians off axis; beyond this the lens model isn't trusted


def tensor(x) -> torch.Tensor:
    return torch.tensor(np.asarray(x), dtype=torch.float32, device=DEV)


def project(dirs: torch.Tensor, cam: np.ndarray) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Where a direction (x forward, y right, z down) lands in the photo: column, row, angle off axis."""
    a, h, v, o = tensor(cam[1]), tensor(cam[2]), tensor(cam[3]), tensor(cam[4] / np.linalg.norm(cam[4]))
    r0, r1, r2 = (float(x) for x in cam[5])
    d = dirs / dirs.norm(dim=-1, keepdim=True)
    along = d @ o
    side = d - along[..., None] * o
    size = side.norm(dim=-1)
    angle = torch.atan2(size, along)
    # In this lens the distance from the center grows with the angle itself, not its tangent.
    stretch = angle * (1 + r0 + r1 * angle**2 + r2 * angle**4)
    p = o + side / (size[..., None] + 1e-9) * stretch[..., None]
    depth = p @ a
    return p @ h / depth, p @ v / depth, angle


def rotation(q) -> torch.Tensor:
    """Quaternion (cosine first) to the matrix that turns body directions into log directions."""
    w, x, y, z = np.asarray(q, float) / np.linalg.norm(q)
    return tensor(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
            [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
            [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
        ]
    )


@functools.lru_cache(maxsize=32)
def _ground(size: int, sx: float, sy: float) -> tuple[torch.Tensor, torch.Tensor]:
    step = (torch.arange(size * FINE, device=DEV) + 0.5) / FINE - size / 2
    north, east = torch.meshgrid(-step * sy, step * sx, indexing="ij")
    return east, north


def flatten(photo, quat, height: float, heading: float, sx: float, sy: float, size: int = 144):
    """The ground under the helicopter seen from straight above, north up, one value per map pixel."""
    east, north = _ground(size, sx, sy)
    c, s = float(np.cos(heading)), float(np.sin(heading))
    in_log = torch.stack([c * north + s * east, -s * north + c * east, torch.full_like(east, float(height))], -1)
    col, row, angle = project(in_log @ rotation(quat), CAMERA)
    seen = (col > 2) & (col < WIDTH - 3) & (row > 2) & (row < HEIGHT - 3) & (angle < WIDEST)
    where = torch.stack([col / ((WIDTH - 1) / 2) - 1, row / ((HEIGHT - 1) / 2) - 1], -1)[None]
    fine = F.grid_sample(photo[None, None], where, align_corners=True)[0, 0]
    seen = seen.float()
    total = F.avg_pool2d((fine * seen)[None, None], FINE)[0, 0]
    share = F.avg_pool2d(seen[None, None], FINE)[0, 0]
    mask = (share > 0.99).float()
    return total / (share + 1e-6) * mask, mask

"""Spots inside a region that keep away from walls and obstacles."""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np

from doomgen.algorithms.sampling import DartThrowing, Sampling
from doomgen.algorithms.tessellation import lloyd_relax, sample_points
from doomgen.defaults import SPOT_SPACING
from doomgen.engine.limits import PLAYER_RADIUS
from doomgen.geometry.free_space import Obstacle, free_space
from doomgen.shapes import XY, Region, polygonal, rect

MAX_SPOTS = 1500
DART_THROWING = DartThrowing()


def relaxed_spots(
    region: Region,
    *,
    spacing: float = SPOT_SPACING,
    clearance: float = PLAYER_RADIUS,
    rng: np.random.Generator,
    obstacles: Iterable[Obstacle] = (),
) -> list[XY]:
    """Spots all over a region that are evenly spread, about `spacing` apart."""
    free = free_space(region, clearance, obstacles)
    if free.is_empty:
        return []
    count = max(1, min(MAX_SPOTS, round(free.area / spacing**2)))
    return [(x, y) for x, y in lloyd_relax(free, count, rng).tolist()]


def random_spots(
    free: Region,
    count: int,
    *,
    spacing: float,
    clearance: float,
    rng: np.random.Generator,
    sampling: Sampling = DART_THROWING,
) -> list[XY]:
    """Up to `count` random spots in `free`.

    They are `spacing` apart as long as there is room for that. The rest goes
    anywhere in between where things with the radius `clearance` do not overlap.
    """
    if free.is_empty or count <= 0:
        return []
    size = 2 * clearance
    spots: list[XY] = []
    for x, y in sampling.sample(free, count, spacing, rng).tolist():
        if all(max(abs(x - a), abs(y - b)) >= size for a, b in spots):
            spots.append((x, y))

    taken = [rect(x, y, 2 * size, 2 * size) for x, y in spots]
    while len(spots) < count:
        for square in taken:
            free = polygonal(free.difference(square), min_area=1.0)
        if free.is_empty:
            break
        [(x, y)] = sample_points(free, 1, rng).tolist()
        spots.append((x, y))
        taken = [rect(x, y, 2 * size, 2 * size)]
    return spots

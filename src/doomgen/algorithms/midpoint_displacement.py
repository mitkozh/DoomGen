"""Midpoint displacement, which turns a straight line into a rough one."""

from __future__ import annotations

import itertools
import math

import numpy as np

from doomgen.shapes import XY


def displace_midpoints(
    start: XY,
    end: XY,
    size: float,
    smoothness: float,
    shortest: float,
    rng: np.random.Generator,
) -> list[XY]:
    """The points of a line whose middle moves sideways, then that of each half.

    The first one moves by up to `size` and those after it by less, depending on the
    `smoothness`. No piece is halved below `shortest`.
    """
    points = [start, end]
    while math.dist(start, end) / (len(points) - 1) >= 2 * shortest:
        finer = [points[0]]
        for one, other in itertools.pairwise(points):
            finer += [_move_middle(one, other, float(rng.uniform(-size, size))), other]
        points = finer
        size *= 2**-smoothness
    return points


def _move_middle(start: XY, end: XY, distance: float) -> XY:
    length = max(math.dist(start, end), 1e-9)
    return (
        (start[0] + end[0]) / 2 - (end[1] - start[1]) / length * distance,
        (start[1] + end[1]) / 2 + (end[0] - start[0]) / length * distance,
    )

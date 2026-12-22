"""Shapes from numbers on a grid."""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry import Polygon
from shapely.ops import unary_union

from doomgen.shapes import XY, Region, polygonal

TURNS = ((0, 0), (1, 0), (1, 1), (0, 1))
"""The corners of a square, in order."""


class Raster:
    """Points on a grid that covers a shape and goes one step further on all sides."""

    def __init__(self, shape: Region, size: float):
        left, bottom, right, top = shape.bounds
        self.size = size
        # In the middle, so that both sides are cut off by the same length.
        columns, rows = (
            max(1, int(np.ceil(length / size - 1e-9)))
            for length in (right - left, top - bottom)
        )
        self._start = (
            (left + right - (columns + 1) * size) / 2,
            (bottom + top - (rows + 1) * size) / 2,
        )
        self.shape = columns + 2, rows + 2
        across, up = np.indices(self.shape)
        self.x = self._start[0] + size * across
        self.y = self._start[1] + size * up

    def covers(self, region: Region) -> NDArray[Any]:
        """Which points are in a region."""
        inside: NDArray[Any] = shapely.contains_xy(region, self.x, self.y)
        return inside

    def closest(self, place: XY, to: NDArray[Any]) -> tuple[int, int]:
        """The closest of some points."""
        distances = np.hypot(self.x - place[0], self.y - place[1])
        found = np.unravel_index(np.where(to, distances, np.inf).argmin(), self.shape)
        return int(found[0]), int(found[1])

    def above(self, values: NDArray[Any], level: float) -> Region:
        """Where the numbers at the points are at least `level`, by marching squares."""
        high = values >= level
        corners = np.stack(
            [
                high[a : self.shape[0] - 1 + a, b : self.shape[1] - 1 + b]
                for a, b in TURNS
            ]
        )
        full = corners.all(axis=0)
        x, y = self.x[:-1, :-1][full], self.y[:-1, :-1][full]
        pieces = [*shapely.box(x, y, x + self.size, y + self.size)]
        for square in np.argwhere(corners.any(axis=0) & ~full).tolist():
            pieces += self._cut_square(values, level, square)
        return polygonal(unary_union(pieces)).simplify(1e-6)

    def _cut_square(
        self, values: NDArray[Any], level: float, square: list[int]
    ) -> list[Polygon]:
        """The parts of a square above the level, with straight lines in between.

        If only two opposite corners are above it, they are connected if the average
        of all four corners is above it too.
        """
        corners = [(square[0] + a, square[1] + b) for a, b in TURNS]
        numbers = [float(values[corner]) for corner in corners]
        points = []
        around = zip([*corners, corners[0]], [*numbers, numbers[0]], strict=True)
        for (start, first), (end, second) in itertools.pairwise(around):
            here = np.array([self.x[start], self.y[start]])
            if first >= level:
                points.append(here)
            if (first >= level) != (second >= level):
                there = np.array([self.x[end], self.y[end]])
                points.append(
                    here + (level - first) / (second - first) * (there - here)
                )
        if len(points) == 6 and sum(numbers) < 4 * level:
            if numbers[0] >= level:
                points = [points[-1], *points[:-1]]
            return [Polygon(points[:3]), Polygon(points[3:])]
        return [Polygon(points)]

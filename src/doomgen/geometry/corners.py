"""Geometry engine that cuts off the corners of areas."""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence

from shapely import remove_repeated_points
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from doomgen.geometry.polygon import PolygonGeometry
from doomgen.shapes import (
    XY,
    Bounds,
    Region,
    as_polygon,
    polygons,
)

SHARPEST_KEPT = math.radians(45)
"""Corners that turn less than this stay, such as those of round areas."""


class CutCornerGeometry(PolygonGeometry):
    """Like exact geometry, but areas have slanted corners."""

    keeps_outlines = False

    def __init__(self, bounds: Bounds | None, size: float):
        super().__init__(bounds)
        self._size = size

    def fit(
        self,
        outline: Region,
        fixed: Sequence[Region] = (),
        others: Sequence[Region] = (),
    ) -> Region:
        parts = [_cut_corners(part, self._size) for part in polygons(outline)]
        return as_polygon(unary_union(parts))


def _cut_corners(outline: Polygon, size: float) -> Polygon:
    corners = orient(remove_repeated_points(outline)).exterior.coords[:-1]
    count = len(corners)
    shell = [
        point
        for number, corner in enumerate(corners)
        for point in _cut(
            corners[number - 1], corner, corners[(number + 1) % count], size
        )
    ]
    return Polygon(shell, outline.interiors)


def _cut(before: XY, corner: XY, after: XY, size: float) -> Iterator[XY]:
    """Two points instead of a corner if it is a sharp turn to the left."""
    turn = _direction(corner, after) - _direction(before, corner)
    if math.remainder(turn, 2 * math.pi) <= SHARPEST_KEPT:
        yield corner
        return
    for other in (before, after):
        share = min(size / math.dist(corner, other), 1 / 3)
        yield (
            corner[0] + share * (other[0] - corner[0]),
            corner[1] + share * (other[1] - corner[1]),
        )


def _direction(start: XY, end: XY) -> float:
    return math.atan2(end[1] - start[1], end[0] - start[0])

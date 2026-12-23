"""Geometry engine that keeps every outline exactly as requested."""

from __future__ import annotations

import math
from collections.abc import Sequence

from shapely.geometry import LineString, MultiLineString, Polygon

from doomgen.defaults import DOOR_DEPTH
from doomgen.geometry.base import Geometry
from doomgen.geometry.layout import PolygonLayout
from doomgen.geometry.routing import CorridorRoute, route_corridor
from doomgen.shapes import Bounds, Region, as_polygon


class PolygonGeometry(Geometry):
    """Straight walls, orthogonal corridors and rectangular doors."""

    keeps_outlines = True

    def __init__(self, bounds: Bounds | None = None):
        self.bounds = bounds

    def fit(
        self,
        outline: Region,
        fixed: Sequence[Region] = (),
        others: Sequence[Region] = (),
    ) -> Region:
        return as_polygon(outline)

    def route(
        self, layout: PolygonLayout, start: str, end: str, width: float
    ) -> CorridorRoute | None:
        return route_corridor(
            layout.region(start),
            layout.region(end),
            width,
            lambda near: layout.occupied((start, end), near),
            self.bounds,
        )

    def doorway(
        self,
        layout: PolygonLayout,
        start: str,
        end: str,
        width: float,
        depth: float = DOOR_DEPTH,
    ) -> Polygon | None:
        return door_strip(layout.shared_boundary(start, end), width, depth)


def door_strip(
    border: LineString | MultiLineString, width: float, depth: float = DOOR_DEPTH
) -> Polygon | None:
    """Rectangle in the middle of the longest straight piece of `border`.

    It is as long as that piece if the piece is shorter than `width`.
    """
    wall = _longest_straight_run(border)
    if wall is None or wall.length < 1:
        return None

    (x1, y1), (x2, y2) = wall.coords
    ux, uy = (x2 - x1) / wall.length, (y2 - y1) / wall.length
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    half_width = min(width, wall.length) / 2
    half_depth = max(depth, 2) / 2
    return Polygon(
        (
            mx + ux * along * half_width - uy * across * half_depth,
            my + uy * along * half_width + ux * across * half_depth,
        )
        for along, across in ((-1, -1), (1, -1), (1, 1), (-1, 1))
    )


def _longest_straight_run(
    boundary: LineString | MultiLineString,
) -> LineString | None:
    if boundary.is_empty:
        return None
    lines = boundary.geoms if isinstance(boundary, MultiLineString) else [boundary]
    runs = [run for line in lines for run in _straight_runs(line)]
    return max(runs, key=lambda run: run.length)


def _straight_runs(line: LineString) -> list[LineString]:
    first, *rest = line.coords
    runs = []
    start = end = first
    for point in rest:
        if end != start and not _is_collinear(start, end, point):
            runs.append(LineString([start, end]))
            start = end
        end = point
    runs.append(LineString([start, end]))
    return runs


def _is_collinear(
    a: tuple[float, ...], b: tuple[float, ...], c: tuple[float, ...]
) -> bool:
    cross = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return abs(cross) <= 1e-6 * max(1.0, math.dist(a, b) ** 2)

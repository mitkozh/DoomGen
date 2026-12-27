"""Places on walls and in front of them."""

from __future__ import annotations

import itertools
import math
from collections.abc import Iterable, Iterator, Sequence

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.base import BaseGeometry

from doomgen.shapes import XY, Region


def find_panel(
    region: Region,
    walls: BaseGeometry,
    width: int,
    depth: int,
    near: XY | None,
    rng: np.random.Generator,
) -> Polygon | None:
    """A flat piece of a region along one of its walls.

    It is as close to a point as possible, or at a random place without one. None
    if every wall is too short.
    """
    for back in find_stretches(walls, width, near, rng):
        for side in (1, -1):
            panel = _widen(back, side * depth)
            if region.covers(panel):
                return panel
    return None


def cut_panel(panel: Polygon, lengths: Sequence[float]) -> list[Polygon]:
    """Pieces of a panel with these lengths along its wall, and the rest of it."""
    start, end, *front, _ = map(Point, panel.exterior.coords)
    back, front_line = LineString([start, end]), LineString(front[::-1])
    cuts = [0, *itertools.accumulate(lengths), back.length]
    ends = [
        [
            (round(point.x), round(point.y))
            for line in (back, front_line)
            for point in [line.interpolate(cut / back.length, normalized=True)]
        ]
        for cut in cuts
    ]
    return [Polygon([*one, *other[::-1]]) for one, other in itertools.pairwise(ends)]


def find_stretches(
    walls: BaseGeometry, width: int, near: XY | None, rng: np.random.Generator
) -> Iterator[LineString]:
    """A stretch of every wall that is long enough, the closest one first.

    On slanted walls, it is the whole wall, as only their corners are on the grid.
    """
    lines = [line for line in _straight_lines(walls) if line.length >= width]
    for line in _in_order(lines, near, rng):
        yield line if _is_slanted(line) else _piece_of(line, width, near, rng)


def _straight_lines(walls: BaseGeometry) -> Iterator[LineString]:
    """The walls from corner to corner, without slanted ones that end elsewhere."""
    merged = shapely.line_merge(shapely.multilinestrings(shapely.get_parts(walls)))
    for wall in shapely.get_parts(merged.simplify(0)):
        for corners in itertools.pairwise(wall.coords):
            line = LineString(corners)
            if not _is_slanted(line) or shapely.set_precision(line, 1).equals(line):
                yield line


def _in_order(
    lines: list[LineString], near: XY | None, rng: np.random.Generator
) -> Iterable[LineString]:
    """The closest lines first, or the longer the more likely without a point."""
    if near:
        return sorted(lines, key=Point(near).distance)
    if not lines:
        return lines
    lengths = np.array([line.length for line in lines])
    order = rng.choice(len(lines), len(lines), replace=False, p=lengths / lengths.sum())
    return (lines[number] for number in order)


def _is_slanted(line: LineString) -> bool:
    (x1, y1), (x2, y2) = line.coords
    return bool(x1 != x2 and y1 != y2)


def _piece_of(
    line: LineString, width: int, near: XY | None, rng: np.random.Generator
) -> LineString:
    """A stretch of a horizontal or vertical line, with its ends on the grid."""
    space = line.length - width
    if near:
        start = min(max(line.project(Point(near)) - width / 2, 0), space)
    else:
        start = rng.uniform(0, space)
    ends = [line.interpolate(math.floor(start) + shift) for shift in (0, width)]
    return LineString([(round(end.x), round(end.y)) for end in ends])


def _widen(line: LineString, depth: int) -> Polygon:
    """A strip on the left of a line, or on its right if the depth is negative."""
    back = list(line.coords)
    (x1, y1), (x2, y2) = back
    dx, dy = (depth * (y1 - y2) / line.length, depth * (x2 - x1) / line.length)
    front: Iterator[XY] = ((round(x + dx), round(y + dy)) for x, y in reversed(back))
    return Polygon([*back, *front])

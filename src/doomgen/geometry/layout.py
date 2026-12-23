"""The shapes of all areas of a map, which are added one by one."""

from __future__ import annotations

import itertools
import math
from collections import Counter
from collections.abc import Collection, Sequence
from typing import get_args

import shapely
from shapely.geometry import LineString, MultiLineString, Polygon
from shapely.ops import linemerge, unary_union

from doomgen.engine.limits import MAX_LINE_LENGTH
from doomgen.geometry.arrangement import (
    AreaMode,
    AreaShape,
    Arrangement,
    Edge,
    Segment,
)
from doomgen.geometry.neighbourhoods import Neighbourhoods
from doomgen.shapes import XY, Bounds, Region, Shape, as_polygon, polygonal


class PolygonLayout:
    """Keeps the shapes of all areas, and knows which space each of them gets."""

    def __init__(self, bounds: Bounds | None = None):
        self.bounds = bounds
        self.shapes: list[AreaShape] = []
        self.version = 0
        self._voids: Region = Polygon()
        self._arrangement: Arrangement | None = Arrangement(())
        self._neighbourhoods = Neighbourhoods()

    def add(
        self, area_id: str | None, polygon: Shape, mode: AreaMode = "claim_void"
    ) -> Region:
        """Add a shape to an area; returns it with its corners on whole units."""
        if mode not in get_args(AreaMode):
            raise ValueError(f"Unknown area mode: {mode!r}")
        poly = as_polygon(polygon)
        if self.bounds is not None and not poly.is_empty:
            poly = polygonal(poly.intersection(shapely.box(*self.bounds)))
        if poly.is_empty:
            return poly
        shape = AreaShape(area_id, poly, mode)
        self.shapes.append(shape)
        self._neighbourhoods.add(shape)
        self.version += 1
        self._arrangement = None
        return poly

    def copy(self) -> PolygonLayout:
        """The same shapes, to try something out."""
        other = PolygonLayout(self.bounds)
        for shape in self.shapes:
            other.add(shape.area_id, shape.polygon, shape.mode)
        other._voids = self._voids
        return other

    def set_void(self, polygon: Shape) -> None:
        """Remove the space inside `polygon` from every area added so far.

        It also counts as occupied from now on.
        """
        self._voids = polygonal(
            unary_union([self._voids, self.add(None, polygon, "overwrite")])
        )

    def __contains__(self, area_id: str) -> bool:
        """Whether the area was given any shape, even if others cover it now."""
        return any(shape.area_id == area_id for shape in self.shapes)

    def regions(self) -> dict[str, Region]:
        """The final shape of every area that has space left."""
        return dict(self._resolved.regions)

    def region(self, area_id: str) -> Region:
        return self._around(area_id).regions.get(area_id, Polygon())

    def occupied(
        self, exclude: Collection[str] = (), near: Region | None = None
    ) -> Region:
        """Union of all voids and of all areas but those in `exclude`.

        With `near`, areas that cannot overlap it are left out as well.
        """
        if near is None:
            regions = self._resolved.regions
            names = set(regions)
        else:
            names = self._neighbourhoods.areas_near(near).difference(exclude)
            regions = self._around(*names).regions
        found = [
            region
            for name, region in regions.items()
            if name in names and name not in exclude
        ]
        return polygonal(unary_union([self._voids, *found]))

    def area_at(self, x: float, y: float) -> str | None:
        """Owner area at a point, or None for void."""
        return self._resolved.owner_at(x, y)

    def shared_boundary(self, a: str, b: str) -> MultiLineString | LineString:
        """Merged boundary lines shared by areas `a` and `b`."""
        segments = self._around(a, b).borders.get((min(a, b), max(a, b)), [])
        if not segments:
            return MultiLineString()
        return linemerge([LineString(segment) for segment in segments])

    def touching_pairs(self) -> set[tuple[str, str]]:
        """All pairs of non-void areas that share at least one boundary segment."""
        return {
            (front, back) for front, back in self._resolved.borders if back is not None
        }

    def neighbours(self, area_id: str) -> set[str]:
        """The areas that touch another one."""
        return {
            name
            for pair in self._around(area_id).borders
            if area_id in pair
            for name in pair
            if name and name != area_id
        }

    def are_touching(self, a: str, b: str) -> bool:
        """Whether two areas share at least one boundary segment."""
        return (min(a, b), max(a, b)) in self._around(a, b).borders

    def edges(self) -> list[Edge]:
        """The borders of all areas, in pieces that are as long as possible."""
        borders = self._resolved.borders
        degree = Counter(
            point
            for segments in borders.values()
            for segment in segments
            for point in segment
        )
        return [
            Edge(LineString(piece), front, back)
            for (front, back), segments in borders.items()
            for start, end in _merge_collinear(segments, degree)
            for piece in _split_long(start, end)
        ]

    def _around(self, *areas: str) -> Arrangement:
        """The final shapes of these areas, without the rest of the map if possible."""
        if self._arrangement is None and len(areas) < len(self.shapes):
            return self._neighbourhoods.around(areas)
        return self._resolved

    @property
    def _resolved(self) -> Arrangement:
        if self._arrangement is None:
            self._arrangement = Arrangement(self.shapes)
        return self._arrangement


def _split_long(start: XY, end: XY) -> list[Segment]:
    """Equal pieces that are short enough for a map and meet at whole units."""
    length = math.dist(start, end)
    count = max(1, math.ceil(length / MAX_LINE_LENGTH))
    between = [
        (
            float(round(start[0] + (end[0] - start[0]) * number / count)),
            float(round(start[1] + (end[1] - start[1]) * number / count)),
        )
        for number in range(1, count)
    ]
    points = [start, *between, end]
    return list(itertools.pairwise(points))


def _is_collinear(a: XY, b: XY, c: XY, tolerance: float = 1e-6) -> bool:
    cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
    longest = max(math.dist(a, b) * math.dist(b, c), 1.0)
    return abs(cross) <= tolerance * longest


def _merge_collinear(segments: Sequence[Segment], degree: Counter[XY]) -> list[Segment]:
    """Join segments that continue each other where no other segment ends."""
    after = {segment[0]: segment for segment in segments}
    before = {segment[1]: segment for segment in segments}
    used: set[Segment] = set()
    merged = []
    for segment in segments:
        if segment in used:
            continue
        used.add(segment)
        start, end = segment
        while degree[start] == 2 and (previous := before.get(start)):
            if previous in used or not _is_collinear(previous[0], start, end):
                break
            used.add(previous)
            start = previous[0]
        while degree[end] == 2 and (following := after.get(end)):
            if following in used or not _is_collinear(start, end, following[1]):
                break
            used.add(following)
            end = following[1]
        merged.append((start, end))
    return merged

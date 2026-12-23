"""Cutting a corridor route into a slope with a level landing at either end."""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from typing import NamedTuple

from shapely.geometry import LineString
from shapely.ops import substring, unary_union

from doomgen.geometry.routing import CorridorRoute
from doomgen.geometry.stairs import extent, outside_rooms
from doomgen.shapes import Region, polygonal, polygons, snap

LANDING = 16
"""Shortest length of a landing."""


class RampPieces(NamedTuple):
    """The slope meets the landings in two parallel lines."""

    first: Region
    slope: Region
    last: Region

    @property
    def length(self) -> float:
        """Length of the slope."""
        return float(self.first.distance(self.last))


def cut_ramp(route: CorridorRoute, start: Region, end: Region) -> RampPieces | None:
    """Put the slope on the longest straight part of a route between two areas."""
    space = outside_rooms(route, start, end)
    corners = route.centerline.simplify(route.width / 2).coords
    found = [
        pieces
        for corner, following in itertools.pairwise(corners)
        for run in _straight_runs(
            LineString([corner, following]),
            route.width,
            space,
            unary_union([start, end]),
        )
        if (pieces := _cut(space, run, route.width, start, end))
    ]
    return max(found, key=lambda pieces: pieces.length, default=None)


def _straight_runs(
    leg: LineString, width: float, space: Region, areas: Region
) -> Iterator[LineString]:
    """The parts of a leg that are clear of bends and of the areas at the ends."""
    inside = leg.buffer(width / 2 - 1, cap_style="flat")
    around = leg.buffer(width + 1, cap_style="flat").difference(
        leg.buffer(width, cap_style="flat")
    )
    blocks = polygons(inside.intersection(areas)) + polygons(around.intersection(space))
    position = 0.0
    for start, end in sorted(extent(leg, block) for block in blocks):
        if start - position > 2 * LANDING:
            yield substring(leg, position + LANDING, start - LANDING)
        position = max(position, end)
    if leg.length - position > 2 * LANDING:
        yield substring(leg, position + LANDING, leg.length - LANDING)


def _cut(
    space: Region, run: LineString, width: float, start: Region, end: Region
) -> RampPieces | None:
    """The space along a run, and what is left of it before and after."""
    slope = polygonal(space.intersection(run.buffer(width, cap_style="flat")))
    landings = polygons(space.difference(slope))
    first, last = (
        snap(unary_union([part for part in landings if part.distance(area) < 1]))
        for area in (start, end)
    )
    if first.is_empty or last.is_empty or first.intersects(last):
        return None
    return RampPieces(first, snap(slope), last)

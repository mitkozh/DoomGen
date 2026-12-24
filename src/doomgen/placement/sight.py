"""Whether players can see each other."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from functools import cache
from typing import NamedTuple, TypeAlias

import shapely
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

from doomgen.engine.limits import PLAYER_HEIGHT
from doomgen.geometry.arrangement import Edge
from doomgen.shapes import XY, Region

EYE_HEIGHT = PLAYER_HEIGHT * 3 / 4
NEAR = 1e-6
"""The distance of what touches a player."""

Slopes: TypeAlias = tuple[float, float]


class Gap(NamedTuple):
    """The opening between two areas."""

    bottom: float
    top: float


class Block(NamedTuple):
    """A solid floor in the air, which players only see past."""

    region: Region
    bottom: float
    top: float


class Sightlines:
    """Finds out what blocks the view, like the engine does it."""

    def __init__(
        self,
        edges: Sequence[Edge],
        find_gap: Callable[[str, str], Gap | None],
        blocks: Sequence[Block] = (),
    ):
        """`find_gap` returns None for areas with a wall between them."""
        self._edges = edges
        self._find_gap = cache(find_gap)
        self._tree = STRtree([edge.line for edge in edges])
        self._blocks = blocks

    def is_clear(
        self, start: XY, end: XY, start_floor: float, end_floor: float
    ) -> bool:
        """Whether a player at `start` sees any part of one at `end`."""
        view = LineString([start, end])
        if view.length == 0:
            return True
        eye = start_floor + EYE_HEIGHT
        lowest: float = (end_floor - eye) / view.length
        highest: float = (end_floor + PLAYER_HEIGHT - eye) / view.length
        for number in self._tree.query(view, predicate="intersects"):
            edge = self._edges[number]
            gap = self._find_gap(edge.front, edge.back) if edge.back else None
            if gap is None:
                return False
            crossing = shapely.intersection(view, edge.line)
            distance = max(view.project(crossing.representative_point()), NEAR)
            lowest = max(lowest, (gap.bottom - eye) / distance)
            highest = min(highest, (gap.top - eye) / distance)
            if lowest >= highest:
                return False
        for hidden, visible in sorted(self._hidden_slopes(view, eye)):
            if hidden > lowest:
                return True
            lowest = max(lowest, visible)
        return lowest < highest

    def _hidden_slopes(self, view: LineString, eye: float) -> Iterator[Slopes]:
        """Between which slopes every block hides what is behind it."""
        for block in self._blocks:
            crossings = shapely.get_parts(shapely.intersection(view, block.region))
            for part in crossings[~shapely.is_empty(crossings)]:
                distances = [
                    max(view.project(Point(spot)), NEAR) for spot in part.coords
                ]
                yield (
                    min((block.bottom - eye) / distance for distance in distances),
                    max((block.top - eye) / distance for distance in distances),
                )

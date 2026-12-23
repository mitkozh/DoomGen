"""Cutting a corridor route into walkable steps."""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Iterable

import shapely
from shapely.geometry import LineString
from shapely.ops import substring, unary_union

from doomgen.engine.limits import PLAYER_RADIUS
from doomgen.geometry.free_space import free_space, walkable_space
from doomgen.geometry.layout import PolygonLayout
from doomgen.geometry.routing import CorridorRoute
from doomgen.shapes import Region, polygonal, polygons

Steps = list[Region]


def step_heights(start: int, end: int, count: int) -> list[int]:
    """Floors of `count` even steps between two floors."""
    return [
        round(start + (end - start) * number / (count + 1))
        for number in range(1, count + 1)
    ]


class StairCutter:
    """Splits one route between two areas into steps a player can climb."""

    def __init__(
        self, layout: PolygonLayout, route: CorridorRoute, start: str, end: str
    ):
        self._bounds = layout.bounds
        self._route = route
        self._start = start
        self._end = end
        zone = route.polygon.buffer(1.0)
        self._regions = {
            name: region
            for name, region in layout.regions().items()
            if name in (start, end) or region.intersects(zone)
        }
        self._landings = [
            free_space(self._regions[name], PLAYER_RADIUS) for name in (start, end)
        ]

    def cut_most(self, limit: int, preferred: int = 1) -> Steps | None:
        """As many steps as fit, up to `limit`.

        Long stairs are searched within a budget, which may miss the exact
        maximum; the search goes on while there are fewer than `preferred`.
        """
        limit = min(limit, max(1, math.floor(self._length())))
        budget = max(256, 4 * limit)
        if limit * (limit + 1) // 2 <= budget:
            return self._first(range(limit, 0, -1))
        return self._first(range(limit, limit - 4, -1)) or self._search(
            limit, preferred, budget
        )

    def cut(self, count: int) -> Steps | None:
        """Exactly `count` consecutive steps, or None if they would not be walkable."""
        if any(landing.is_empty for landing in self._landings):
            return None
        pieces = slice_route(
            self._route, self._regions[self._start], count, self._regions[self._end]
        )
        if len(pieces) != count or any(piece.is_empty for piece in pieces):
            return None

        names = [f"__step_{index}" for index in range(count)]
        trial = PolygonLayout(self._bounds)
        for name, region in [*self._regions.items(), *zip(names, pieces, strict=True)]:
            trial.add(name, region, "claim_void")
        chain = [self._start, *names, self._end]
        return pieces if self._is_walkable(trial, chain) else None

    def _length(self) -> float:
        """Length of the route between the two areas."""
        between = outside_rooms(
            self._route, self._regions[self._start], self._regions[self._end]
        )
        first, last = extent(self._route.centerline, between)
        return last - first

    def _first(self, counts: Iterable[int]) -> Steps | None:
        return next(filter(None, map(self.cut, counts)), None)

    def _search(self, limit: int, preferred: int, budget: int) -> Steps | None:
        """Bisect below `limit`, then try the counts just above the best one."""
        best = self.cut(1)
        if best is None:
            return None
        trials = _Trials(self.cut, {1, *range(limit - 3, limit + 1)}, budget - 1)
        best = trials.bisect(2, limit - 1) or best
        nearby = range(min(limit - 1, len(best) + 4), len(best), -1)
        best = trials.first(nearby) or best
        if len(best) < preferred:
            enough = range(max(len(best) + 1, preferred), limit)
            best = trials.first(enough) or best
        return best

    def _is_walkable(self, layout: PolygonLayout, chain: list[str]) -> bool:
        links = {frozenset(pair) for pair in itertools.pairwise(chain)}
        if any(
            layout.shared_boundary(*link).length <= 2 * PLAYER_RADIUS for link in links
        ):
            return False

        free = walkable_space(layout, links, PLAYER_RADIUS, chain)
        return any(
            all(part.intersects(landing) for landing in self._landings)
            for part in polygons(free)
        )


class _Trials:
    """Tries numbers of steps, each only once and only until the budget is used up."""

    def __init__(
        self, cut: Callable[[int], Steps | None], tried: set[int], budget: int
    ):
        self._cut = cut
        self._tried = tried
        self._budget = budget

    def first(self, counts: Iterable[int]) -> Steps | None:
        return next(filter(None, map(self._try, counts)), None)

    def bisect(self, low: int, high: int) -> Steps | None:
        """Look for the most steps by halving the range, as if fewer always fit too."""
        best = None
        while low <= high:
            middle = (low + high) // 2
            if steps := self._try(middle):
                best = steps
                low = middle + 1
            else:
                high = middle - 1
        return best

    def _try(self, count: int) -> Steps | None:
        if count in self._tried or count > self._budget:
            return None
        self._tried.add(count)
        self._budget -= count
        return self._cut(count)


def slice_route(
    route: CorridorRoute, region_a: Region, num_steps: int, region_b: Region
) -> list[Region]:
    """Cut a corridor polygon into `num_steps` consecutive pieces along its centreline.

    Only the part of the route outside the two rooms is divided, so every step
    has the same length. Pieces overlap slightly; add them with `claim_void` in
    order so earlier steps win.
    """
    line = route.centerline
    free = outside_rooms(route, region_a, region_b)
    first, last = extent(line, free)
    if line.project(region_a.centroid) > line.length / 2:
        line = line.reverse()
        first, last = line.length - last, line.length - first

    length = (last - first) / num_steps
    overlap = min(1.0, length * 0.25)
    cuts = [first + number * length for number in range(1, num_steps)]
    pieces = []
    for start, end in zip(
        [0.0, *cuts], [*(cut + overlap for cut in cuts), line.length], strict=True
    ):
        section = substring(line, max(0.0, start), min(line.length, end))
        if section.length > 0:
            slab = section.buffer(
                route.width, cap_style="flat", join_style="mitre", mitre_limit=4.0
            )
            pieces.append(polygonal(route.polygon.intersection(slab)))
    return _fill_gaps(pieces, free)


def outside_rooms(route: CorridorRoute, region_a: Region, region_b: Region) -> Region:
    """The part of the route outside both rooms, or all of it without one."""
    outside = polygonal(route.polygon.difference(unary_union([region_a, region_b])))
    return route.polygon if outside.is_empty else outside


def extent(line: LineString, region: Region) -> tuple[float, float]:
    """Where `region` starts and ends along `line`."""
    corners = shapely.get_coordinates([part.exterior for part in polygons(region)])
    along = shapely.line_locate_point(line, shapely.points(corners))
    return float(along.min()), float(along.max())


def _fill_gaps(pieces: list[Region], area: Region) -> list[Region]:
    """Give each part of `area` missing from `pieces` to the piece it borders most."""
    filled = list(pieces)
    gaps = polygonal(area.difference(unary_union(pieces)), min_area=1.0)
    for gap in polygons(gaps):
        rim = gap.buffer(0.5)
        closest = max(
            range(len(pieces)), key=lambda number: pieces[number].intersection(rim).area
        )
        filled[closest] = polygonal(unary_union([filled[closest], gap]))
    return filled

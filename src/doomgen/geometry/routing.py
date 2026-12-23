"""Finds a way for a corridor between two areas, around everything else."""

from __future__ import annotations

import heapq
import math
from collections.abc import Callable, Collection, Iterable, Iterator
from dataclasses import dataclass
from itertools import chain
from typing import Any, Literal

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from doomgen.engine.limits import PLAYER_RADIUS
from doomgen.shapes import XY, Bounds, Region, polygonal, polygons

RouteKind = Literal["straight", "slanted", "L", "grid", "cells"]
Cell = tuple[int, int]
State = tuple[Cell, Cell]
"""A cell of a path and the direction in which it was entered."""
Blockers = Callable[[Region | None], Region]
"""Finds the space that is taken: at least what overlaps a region, or all of it."""

# How far the stored corridor polygon reaches into the rooms; the arrangement
# trims it back with `claim_void`, which hides integer-snapping gaps.
_OVERLAP = 4.0

# Largest grid that is searched for a way around other areas.
_MAX_CELLS = 160 * 160

# Players are squares, so they need this much space to pass a slanted wall.
PLAYER_DIAGONAL = 2 * PLAYER_RADIUS * math.sqrt(2)

_DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
_AT_REST = (0, 0)
_TURN_COST = 0.5


@dataclass(frozen=True)
class CorridorRoute:
    polygon: Region
    centerline: LineString
    width: float
    kind: RouteKind


def route_corridor(
    region_a: Region,
    region_b: Region,
    width: float,
    blockers: Blockers = lambda near: Polygon(),
    bounds: Bounds | None = None,
) -> CorridorRoute | None:
    """Find a corridor between two regions.

    Those that meet both walls head on come first, because they take the least space.
    After them come vertical and horizontal ones, those with one bend, those from
    middle to middle and those along a grid.
    """
    if region_a.is_empty or region_b.is_empty:
        return None

    def find(kind: RouteKind, paths: Iterable[LineString]) -> Iterator[CorridorRoute]:
        for path in paths:
            band = _band(path, width)
            polygon = linking_part(band, width, region_a, region_b, blockers(band))
            if polygon is not None and not polygon.is_empty:
                yield CorridorRoute(polygon, path, width, kind)

    def search_grid() -> Iterator[CorridorRoute]:
        taken = blockers(None)
        yield from find("grid", _grid_paths(region_a, region_b, width, taken, bounds))

    straight = [*find("straight", _straight_paths(region_a, region_b, width))]
    slanted = [*find("slanted", _middle_line(region_a, region_b))]
    head_on = (
        route
        for route in (*straight, *slanted)
        if _is_head_on(route, region_a, region_b)
    )
    bent = find("L", _bent_paths(region_a, region_b))
    return next(chain(head_on, straight, bent, slanted, search_grid()), None)


def _is_head_on(route: CorridorRoute, region_a: Region, region_b: Region) -> bool:
    """Whether a route meets both walls at a right angle.

    It then covers no more than its width times the distance between the regions. One
    unit more is fine, because corners are on whole units.
    """
    between = route.polygon.difference(unary_union([region_a, region_b]))
    return bool(between.area <= route.width * (region_a.distance(region_b) + 1))


def linking_part(
    band: Region,
    width: float,
    region_a: Region,
    region_b: Region,
    blockers: Region | None = None,
) -> Region | None:
    """The piece of `band` that runs from A to B, or None if there is no single one.

    It reaches slightly into both.
    """
    free = band.difference(unary_union([region_a, region_b]))
    min_contact = min(width - 1, PLAYER_DIAGONAL)
    # Corridors through a thin wall are so short that nothing is left without tails.
    for piece in (*polygons(_without_tails(free, width)), *polygons(free)):
        if (
            piece.area >= 1.0
            and contact(piece, region_a) >= min_contact
            and contact(piece, region_b) >= min_contact
            and (blockers is None or piece.intersection(blockers).area <= 1.0)
        ):
            reach = piece.buffer(_OVERLAP, join_style="mitre")
            return polygonal(band.intersection(reach))
    return None


def _without_tails(free: Region, width: float) -> Region:
    """The space without what is too thin for players, such as strips along a wall."""
    radius = min(width / 2, PLAYER_RADIUS) - 1
    wide = free.buffer(-radius, join_style="mitre").buffer(radius, join_style="mitre")
    return polygonal(wide)


def contact(piece: Region, region: Region) -> float:
    """How much of the border of `region` lies against `piece`."""
    return float(piece.buffer(0.5).intersection(region.boundary).length)


def _band(path: LineString, width: float) -> Region:
    band: Region = path.buffer(
        width / 2.0, cap_style="flat", join_style="mitre", mitre_limit=4.0
    )
    return band


def _anchor(region: Region) -> XY:
    """Whole-unit point inside `region`, at its centre if possible."""
    point = region.centroid
    if not region.contains(point):
        point = region.representative_point()
    # Halves must not depend on noise in the last digits.
    x, y = round(point.x, 6), round(point.y, 6)
    return (round(x), round(y))


def _straight_paths(
    region_a: Region, region_b: Region, width: float
) -> list[LineString]:
    """Vertical and horizontal lines between the regions, the shortest first."""
    ax0, ay0, ax1, ay1 = region_a.bounds
    bx0, by0, bx1, by1 = region_b.bounds
    (acx, acy), (bcx, bcy) = _anchor(region_a), _anchor(region_b)
    xs = _positions(max(ax0, bx0), min(ax1, bx1), width, (acx, bcx))
    ys = _positions(max(ay0, by0), min(ay1, by1), width, (acy, bcy))
    paths = [
        *(LineString([(x, acy), (x, bcy)]) for x in xs),
        *(LineString([(acx, y), (bcx, y)]) for y in ys),
    ]
    return sorted(
        (path for path in paths if path.length > 0), key=lambda path: path.length
    )


def _middle_line(region_a: Region, region_b: Region) -> list[LineString]:
    path = LineString([_anchor(region_a), _anchor(region_b)])
    return [path] if path.length > 0 else []


def _positions(
    low: float, high: float, width: float, preferred: Iterable[float]
) -> list[int]:
    """Where a corridor fits between `low` and `high`: halfway and near `preferred`."""
    low, high = low + width / 2, high - width / 2
    if high < low:
        return []
    near = [min(max(position, low), high) for position in preferred]
    return list(dict.fromkeys(map(round, [(low + high) / 2, *near])))


def _bent_paths(region_a: Region, region_b: Region) -> list[LineString]:
    """Both ways to get from one region to the other with a single bend."""
    (ax, ay), (bx, by) = _anchor(region_a), _anchor(region_b)
    if ax == bx or ay == by:
        return []
    return [
        LineString([(ax, ay), (bx, ay), (bx, by)]),
        LineString([(ax, ay), (ax, by), (bx, by)]),
    ]


def _grid_paths(
    region_a: Region,
    region_b: Region,
    width: float,
    blockers: Region,
    bounds: Bounds | None,
) -> list[LineString]:
    """The best way around the blockers along a grid, if there is one."""
    grid = _Grid(region_a, region_b, width, blockers, bounds)
    path = grid.is_searchable and _cheapest_path(*grid.classify(blockers))
    return [grid.line(path)] if path else []


class _Grid:
    """Square cells around two regions, one of them centred in the first region."""

    def __init__(
        self,
        region_a: Region,
        region_b: Region,
        width: float,
        blockers: Region,
        bounds: Bounds | None,
    ):
        self._regions = region_a, region_b
        self._size = size = float(width)
        x0, y0, x1, y1 = unary_union([region_a, region_b, blockers]).bounds
        x0, y0, x1, y1 = x0 - 2 * size, y0 - 2 * size, x1 + 2 * size, y1 + 2 * size
        if bounds is not None:
            x0, y0 = max(x0, bounds[0]), max(y0, bounds[1])
            x1, y1 = min(x1, bounds[2]), min(y1, bounds[3])

        self._columns: int = math.ceil((x1 - x0) / size)
        self._rows: int = math.ceil((y1 - y0) / size)
        x, y = _anchor(region_a)
        self._origin: XY = (
            x - (math.ceil((x - x0) / size) + 0.5) * size,
            y - (math.ceil((y - y0) / size) + 0.5) * size,
        )

    @property
    def is_searchable(self) -> bool:
        return (
            min(self._columns, self._rows) > 0
            and self._columns * self._rows <= _MAX_CELLS
        )

    def classify(self, blockers: Region) -> tuple[set[Cell], set[Cell], set[Cell]]:
        """The free cells, and those of them in the first and in the second region."""
        # One more than fits, because the origin lies up to a cell outside.
        cells = np.indices((self._columns + 1, self._rows + 1)).reshape(2, -1).T
        low = np.array(self._origin) + cells * self._size
        boxes = shapely.box(*low.T, *(low + self._size).T)

        def covered(region: Region) -> NDArray[Any]:
            area: NDArray[Any] = shapely.area(shapely.intersection(boxes, region))
            return area

        def pick(chosen: NDArray[Any]) -> set[Cell]:
            return {(column, row) for column, row in cells[chosen].tolist()}

        is_free = covered(blockers) <= 1.0
        in_first, in_second = (
            is_free & (covered(region) >= 0.5 * self._size**2)
            for region in self._regions
        )
        return pick(is_free), pick(in_first), pick(in_second & ~in_first)

    def line(self, cells: Collection[Cell]) -> LineString:
        """Line through the cells that reaches half a cell further at both ends."""
        points = [self._center(cell) for cell in cells]
        corners = list(LineString(points).simplify(0).coords)
        corners[0] = self._extend(corners[1], corners[0])
        corners[-1] = self._extend(corners[-2], corners[-1])
        return LineString(corners)

    def _center(self, cell: Cell) -> XY:
        return (
            self._origin[0] + (cell[0] + 0.5) * self._size,
            self._origin[1] + (cell[1] + 0.5) * self._size,
        )

    def _extend(self, start: XY, end: XY) -> XY:
        length = math.dist(start, end)
        return (
            end[0] + (end[0] - start[0]) / length * self._size / 2,
            end[1] + (end[1] - start[1]) / length * self._size / 2,
        )


def _cheapest_path(
    free: set[Cell], starts: set[Cell], goals: set[Cell]
) -> list[Cell] | None:
    """The cheapest way from a start to a goal, found with A*.

    Walking between starts costs nothing and turns cost extra, so paths stay
    straight. The path begins at the last start it visits.
    """
    if not starts or not goals:
        return None
    middle_x, middle_y = (sum(axis) / len(goals) for axis in zip(*goals, strict=True))

    def distance(cell: Cell) -> float:
        return float(abs(cell[0] - middle_x) + abs(cell[1] - middle_y))

    costs: dict[State, float] = {(cell, _AT_REST): 0.0 for cell in starts}
    previous: dict[State, State] = {}
    queue = [(distance(cell), 0.0, cell, _AT_REST) for cell in starts]
    heapq.heapify(queue)
    while queue:
        _, cost, cell, direction = heapq.heappop(queue)
        state = (cell, direction)
        if cell in goals:
            return _trace(previous, state, starts)
        if cost > costs[state]:
            continue
        for neighbour, step, price in _moves(cell, direction, free, starts):
            total = cost + price
            if total < costs.get((neighbour, step), math.inf):
                costs[neighbour, step] = total
                previous[neighbour, step] = state
                estimate = total + distance(neighbour)
                heapq.heappush(queue, (estimate, total, neighbour, step))
    return None


def _moves(
    cell: Cell, direction: Cell, free: set[Cell], starts: set[Cell]
) -> Iterator[tuple[Cell, Cell, float]]:
    """Free neighbours of a cell, with the direction and the cost of each move."""
    for step in _DIRECTIONS:
        neighbour = (cell[0] + step[0], cell[1] + step[1])
        if neighbour in free:
            is_walk = cell not in starts or neighbour not in starts
            is_turn = direction not in (_AT_REST, step)
            yield neighbour, step, is_walk + _TURN_COST * is_turn


def _trace(
    previous: dict[State, State],
    state: State | None,
    starts: set[Cell],
) -> list[Cell]:
    """The cells on the way to `state`, from the last start on."""
    path = []
    while state is not None:
        path.append(state[0])
        if state[0] in starts:
            break
        state = previous.get(state)
    return path[::-1]

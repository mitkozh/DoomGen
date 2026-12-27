"""Short walks over the floor of a map."""

from __future__ import annotations

import itertools
import math
from collections import defaultdict
from collections.abc import Collection, Hashable, Iterable, Iterator, Mapping, Sequence
from functools import lru_cache
from typing import Any, Generic, NamedTuple, TypeAlias, TypeVar

import numpy as np
import shapely
from numpy.typing import NDArray
from scipy.sparse import csr_array, vstack
from scipy.sparse.csgraph import dijkstra
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

from doomgen.shapes import XY, Region

STEP = 64
"""Largest distance between the points on a side at which walks may cross it."""
CROSSING = 1e-6
"""Cost of every crossing, which avoids needless ones."""

SparseMatrix: TypeAlias = Any
"""SciPy has no types of its own, and those of its stubs change with every version."""

FloorT = TypeVar("FloorT", bound=Hashable)


class Jump(NamedTuple, Generic[FloorT]):
    """A way that takes players from anywhere on a floor to one point."""

    start: FloorT
    landing: XY


class Stop(NamedTuple):
    """Where a walk starts or ends."""

    point: XY
    any_floor: bool = False
    """Whether every floor at the point will do, instead of only the lowest."""


class _Ledge(NamedTuple, Generic[FloorT]):
    """The strip of a floor below one that players can only jump down from."""

    floor: FloorT


class _Gate(NamedTuple):
    """A side of a triangle that players cross, or the landing of a jump."""

    left: XY
    right: XY
    target: int
    is_entry: bool = False
    """Whether it leads onto another floor."""
    is_jump: bool = False

    @property
    def middle(self) -> XY:
        (x1, y1), (x2, y2) = self.left, self.right
        return (x1 + x2) / 2, (y1 + y2) / 2

    @property
    def points(self) -> NDArray[Any]:
        """Where walks may cross it, with both ends."""
        count = 1 + math.ceil(math.dist(self.left, self.right) / STEP)
        return np.linspace(self.left, self.right, count)

    def is_at(self, point: XY) -> bool:
        """Whether a point lies on it."""
        side = LineString([self.left, self.right])
        return bool(side.distance(Point(point)) < 1e-3)


class _Search(NamedTuple):
    """The best ways from one place to all points on gates."""

    lengths: NDArray[Any]
    previous: NDArray[Any]
    """The point before each one, or something negative at the start."""


class NavMesh(Generic[FloorT]):
    """All floors cut into triangles, which players cross from side to side.

    Walks go around walls, but not around things.
    """

    def __init__(
        self,
        space: Region,
        floors: Mapping[FloorT, Region],
        steps: Collection[tuple[FloorT, FloorT]],
        jumps: Iterable[Jump[FloorT]] = (),
        ledges: Mapping[FloorT, Region] | None = None,
    ):
        """Players can be in the `space` and take the `steps` from floor to floor.

        Points are on the first of the `floors` that is there. The `ledges` are the
        parts of floors that are too close to a higher one. Players only get there
        when they jump down.
        """
        ledges = ledges or {}
        parts: dict[FloorT | _Ledge[FloorT], Region] = {
            floor: region.difference(ledges.get(floor, Polygon()))
            for floor, region in floors.items()
        }
        parts |= {_Ledge(floor): region for floor, region in ledges.items()}
        self._triangles, self._owners = _triangulate(space, parts)
        self._tree = STRtree(self._triangles)
        self._gates: list[_Gate] = []
        self._walks: defaultdict[int, list[int]] = defaultdict(list)
        self._jumps: defaultdict[int, list[int]] = defaultdict(list)
        drops = {
            (start, _Ledge(end))
            for start, end in steps
            if end in ledges and (end, start) not in steps
        }
        exits = {(_Ledge(floor), floor) for floor in ledges}
        self._link_triangles({*steps} | drops | exits)
        for jump in jumps:
            self._add_jump(jump)
        points = [gate.points for gate in self._gates]
        self._points = np.vstack([np.empty((0, 2)), *points])
        self._gate_of = np.repeat(np.arange(len(points)), [*map(len, points)])
        self._first_point = np.cumsum([0, *map(len, points)])
        self._targets = np.array([gate.target for gate in self._gates], dtype=int)
        self._graph = self._link_points()
        self._search = lru_cache(maxsize=256)(self._find_ways)

    def legs(self, start: Stop, end: Stop) -> list[list[XY]]:
        """The corners of a short walk from `start` to `end`, empty without a way.

        Every jump begins a new leg.
        """
        walks = [
            self._legs_between(start.point, first, end.point, last)
            for first in self._triangles_at(start)
            for last in map(
                self._leave_ledge, self._triangles_at(end), itertools.repeat(end)
            )
        ]
        return min(filter(None, walks), key=length_of, default=[])

    def _legs_between(
        self, start: XY, first: int, end: XY, last: int
    ) -> list[list[XY]]:
        """The legs from a place in one triangle to a place in another."""
        if first == last:
            return [[start, end]]
        gates = self._gates_between(start, first, end, last)
        return list(_split(start, end, gates)) if gates else []

    def _triangles_at(self, stop: Stop) -> list[int]:
        """One triangle for each floor; the point may be off by a unit from rounding."""
        nearest = self._tree.query_nearest(Point(stop.point), max_distance=1.0)
        found = sorted(nearest.tolist())
        if not stop.any_floor:
            return found[:1]
        return list({self._owners[number]: number for number in found}.values())

    def _leave_ledge(self, triangle: int, stop: Stop) -> int:
        """The closest triangle from which players touch a stop below a ledge."""
        owner = self._owners[triangle]
        if not isinstance(owner, _Ledge):
            return triangle
        others = [n for n, one in enumerate(self._owners) if one == owner.floor]
        if not others:
            return triangle
        distances = shapely.distance(self._triangles[others], Point(stop.point))
        return others[int(distances.argmin())]

    def _link_triangles(self, steps: Collection[tuple[Hashable, Hashable]]) -> None:
        sides: defaultdict[tuple[XY, XY], list[int]] = defaultdict(list)
        for number, triangle in enumerate(self._triangles):
            corners = shapely.get_coordinates(triangle).tolist()
            for start, end in itertools.pairwise(map(tuple, corners)):
                sides[start, end].append(number)
        for (start, end), numbers in list(sides.items()):
            for number, target in itertools.product(numbers, sides[end, start]):
                floor, other = self._owners[number], self._owners[target]
                if floor == other or (floor, other) in steps:
                    self._walks[number].append(len(self._gates))
                    self._gates.append(_Gate(end, start, target, floor != other))

    def _add_jump(self, jump: Jump[FloorT]) -> None:
        targets = self._triangles_at(Stop(jump.landing))
        if not targets:
            return
        for number, owner in enumerate(self._owners):
            if owner == jump.start:
                self._jumps[number].append(len(self._gates))
        self._gates.append(_Gate(jump.landing, jump.landing, targets[0], is_jump=True))

    def _gates_between(self, start: XY, first: int, end: XY, last: int) -> list[_Gate]:
        """The gates on the best way from one triangle to another."""
        search = self._search(start, first)
        arrivals = np.flatnonzero(
            (self._targets[self._gate_of] == last) & np.isfinite(search.lengths)
        )
        if not arrivals.size:
            return []
        rest = np.linalg.norm(self._points[arrivals] - end, axis=1)
        point = int(arrivals[np.argmin(search.lengths[arrivals] + rest)])
        crossed = []
        while 0 <= point < len(self._points):
            crossed.append(self._gates[self._gate_of[point]])
            point = int(search.previous[point])
        return crossed[::-1]

    def _find_ways(self, start: XY, triangle: int) -> _Search:
        """The best ways from a place in a triangle."""
        gates = (*self._walks[triangle], *self._jumps[triangle])
        first = self._link(np.array([start]), gates)
        size = len(self._points)
        graph: SparseMatrix = vstack([self._graph, first], format="csr")
        graph.resize(size + 1, size + 1)
        lengths, previous = dijkstra(graph, indices=[size], return_predecessors=True)
        return _Search(lengths[0, :size], previous[0, :size])

    def _link_points(self) -> SparseMatrix:
        """The distances from all points to those that players can cross next."""
        rows = [
            self._link(gate.points, self._after(number))
            for number, gate in enumerate(self._gates)
        ]
        empty: SparseMatrix = csr_array((0, len(self._points)))
        return vstack([empty, *rows], format="csr")

    def _link(self, points: NDArray[Any], gates: Sequence[int]) -> SparseMatrix:
        """The distances from some points to those on the gates, one row for each."""
        size = len(self._points)
        if not gates:
            return csr_array((len(points), size))
        columns = np.concatenate(
            [np.arange(*self._first_point[gate : gate + 2]) for gate in gates]
        )
        walks = np.linalg.norm(points[:, None] - self._points[columns], axis=2)
        is_jump = [self._gates[number].is_jump for number in self._gate_of[columns]]
        lengths = np.where(is_jump, 0, walks) + CROSSING
        ends = np.arange(len(points) + 1) * len(columns)
        return csr_array(
            (lengths.ravel(), np.tile(columns, len(points)), ends),
            shape=(len(points), size),
        )

    def _after(self, number: int) -> Sequence[int]:
        """The gates that players can take next."""
        gate = self._gates[number]
        jumps = self._jumps[gate.target]
        if jumps and gate.is_entry:
            return jumps
        return self._walks[gate.target]


def length_of(legs: Iterable[Sequence[XY]]) -> float:
    return sum(math.dist(*step) for leg in legs for step in itertools.pairwise(leg))


def _triangulate(
    space: Region, floors: Mapping[FloorT, Region]
) -> tuple[NDArray[Any], list[FloorT]]:
    """Triangles that share whole sides, each on one floor."""
    names, regions = list(floors), list(floors.values())
    lines = unary_union([space.boundary, *(region.boundary for region in regions)])
    faces = shapely.get_parts(shapely.polygonize([lines]))
    points = shapely.point_on_surface(faces)
    inside = shapely.contains(space, points)
    faces, points = faces[inside], points[inside]
    numbers, owners = STRtree(regions).query(points, predicate="within")
    order = np.lexsort((owners, numbers))
    faces, owners = faces[numbers[order]], owners[order]
    parts, face = shapely.get_parts(
        shapely.constrained_delaunay_triangles(faces), return_index=True
    )
    triangles = shapely.orient_polygons(parts, exterior_cw=False)
    return triangles, [names[owner] for owner in owners[face].tolist()]


def _split(start: XY, end: XY, gates: Sequence[_Gate]) -> Iterator[list[XY]]:
    """The legs between jumps, each as straight as possible."""
    crossed: list[_Gate] = []
    for gate in gates:
        if not gate.is_jump:
            crossed.append(gate)
            continue
        if crossed:
            yield _straighten(start, crossed[-1].middle, crossed[:-1])
        start, crossed = gate.left, []
    yield _straighten(start, end, crossed)


def _straighten(start: XY, end: XY, gates: Sequence[_Gate]) -> list[XY]:
    """Pull the walk tight around the corners of the gates that it crosses.

    This is the funnel algorithm: both sides of the view through the gates
    narrow until they cross at a corner, from which it starts again.
    """
    gates = [*itertools.dropwhile(lambda gate: gate.is_at(start), gates)]
    while gates and gates[-1].is_at(end):
        gates.pop()
    sides = [(gate.left, gate.right) for gate in gates] + [(end, end)]
    corners = [start]
    apex = left = right = start
    left_index = right_index = -1
    index = 0
    while index < len(sides):
        next_left, next_right = sides[index]
        if _turn(apex, right, next_right) >= 0:
            if apex == right or _turn(apex, left, next_right) < 0:
                right, right_index = next_right, index
            else:
                corners.append(left)
                apex = right = left
                index = right_index = left_index
                index += 1
                continue
        if _turn(apex, left, next_left) <= 0:
            if apex == left or _turn(apex, right, next_left) > 0:
                left, left_index = next_left, index
            else:
                corners.append(right)
                apex = left = right
                index = left_index = right_index
                index += 1
                continue
        index += 1
    return [corner for corner, _ in itertools.groupby([*corners, end])]


def _turn(origin: XY, first: XY, second: XY) -> float:
    """Positive if `second` lies to the left of `first`, seen from `origin`."""
    return (first[0] - origin[0]) * (second[1] - origin[1]) - (first[1] - origin[1]) * (
        second[0] - origin[0]
    )

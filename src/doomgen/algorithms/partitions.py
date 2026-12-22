"""Algorithms that divide a space into rooms."""

from __future__ import annotations

import itertools
from abc import abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, TypeAlias

import numpy as np
import shapely
from scipy.spatial import Delaunay, QhullError
from shapely.geometry import Polygon, box

from doomgen.shapes import Bounds, Region, polygonal, polygons
from doomgen.storage import AtLeast, InvalidValue, Storable

Pair: TypeAlias = tuple[int, int]
_Count: TypeAlias = Annotated[int, AtLeast(1)]


@dataclass(frozen=True)
class Partition(Storable, is_base=True):
    """Divides a space into pieces for rooms."""

    @abstractmethod
    def split(
        self, space: Region, gap: float, rng: np.random.Generator
    ) -> list[Polygon]:
        """The pieces, each with half of the `gap` between rooms on all its sides."""

    def neighbours(self, pieces: Sequence[Polygon], shared: float) -> list[Pair]:
        """The pieces whose common border is at least as long as `shared`."""
        return [
            (first, second)
            for (first, one), (second, other) in itertools.combinations(
                enumerate(pieces), 2
            )
            if one.distance(other) < 1e-6
            and one.intersection(other).length >= shared - 1e-6
        ]


@dataclass(frozen=True)
class Grid(Partition):
    """Pieces of the same size in rows and columns."""

    columns: _Count
    rows: _Count

    def split(
        self, space: Region, gap: float, rng: np.random.Generator
    ) -> list[Polygon]:
        left, bottom, right, top = space.bounds
        across = np.linspace(left, right, self.columns + 1).round().tolist()
        up = np.linspace(bottom, top, self.rows + 1).round().tolist()
        return _cut(
            space,
            [
                (x, y, beside, above)
                for x, beside in itertools.pairwise(across)
                for y, above in itertools.pairwise(up)
            ],
        )


@dataclass(frozen=True)
class BSP(Partition):
    """Binary space partitioning, which splits the largest piece again and again.

    There are fewer than `count` pieces if there is no space for more.
    """

    count: _Count = 8
    smallest: _Count = 256
    """Length of the shortest walls."""

    def split(
        self, space: Region, gap: float, rng: np.random.Generator
    ) -> list[Polygon]:
        smallest = self.smallest + gap
        pieces: list[Bounds] = [space.bounds]
        while len(pieces) < self.count:
            pieces.sort(key=lambda piece: box(*piece).area)
            wide = (one for one in reversed(pieces) if max(_sides(one)) >= 2 * smallest)
            largest = next(wide, None)
            if largest is None:
                break
            pieces.remove(largest)
            pieces += self._halve(largest, smallest, rng)
        return _cut(space, pieces)

    def _halve(
        self, piece: Bounds, smallest: float, rng: np.random.Generator
    ) -> list[Bounds]:
        """Two pieces, cut across the longer side."""
        left, bottom, right, top = piece
        width, height = _sides(piece)
        room = max(width, height) - 2 * smallest
        at = smallest + int(rng.integers(int(room) + 1))
        if width >= height:
            return [(left, bottom, left + at, top), (left + at, bottom, right, top)]
        return [(left, bottom, right, bottom + at), (left, bottom + at, right, top)]


@dataclass(frozen=True)
class RandomRooms(Partition):
    """Rectangles at random places that do not overlap, with rock in between.

    There are fewer than `count` if there is no space for more.
    """

    count: _Count = 8
    smallest: _Count = 256
    """Length of the shortest walls."""
    largest: _Count = 512
    tries: _Count = 50
    """Random places to try for each room."""

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.largest < self.smallest:
            raise InvalidValue(("largest", f"is less than smallest, {self.smallest}"))

    def split(
        self, space: Region, gap: float, rng: np.random.Generator
    ) -> list[Polygon]:
        left, bottom, right, top = space.bounds
        rooms: list[Polygon] = []
        for _ in range(self.tries * self.count):
            width, height = rng.integers(self.smallest, self.largest + 1, 2) + gap
            x = left + rng.random() * (right - left - width)
            y = bottom + rng.random() * (top - bottom - height)
            room = box(round(x), round(y), round(x) + width, round(y) + height)
            is_free = not any(shapely.intersects(rooms, room))
            if is_free and space.buffer(1e-6).contains(room):
                rooms.append(room)
            if len(rooms) == self.count:
                break
        return rooms

    def neighbours(self, pieces: Sequence[Polygon], shared: float) -> list[Pair]:
        """Those that the Delaunay triangulation of their middles joins."""
        middles = np.array([piece.centroid.coords[0] for piece in pieces])
        try:
            triangles = Delaunay(middles).simplices
        except (QhullError, ValueError):
            order = np.lexsort(middles.T).tolist() if len(pieces) else []
            return [*itertools.pairwise(order)]
        found = {
            (min(pair), max(pair))
            for triangle in triangles.tolist()
            for pair in itertools.combinations(triangle, 2)
        }
        return sorted(found)


def _sides(piece: Bounds) -> tuple[float, float]:
    left, bottom, right, top = piece
    return right - left, top - bottom


def _cut(space: Region, pieces: Sequence[Bounds]) -> list[Polygon]:
    """What is inside of the space, at most one polygon for each piece."""
    inside = (polygons(polygonal(space.intersection(box(*piece)))) for piece in pieces)
    return [max(parts, key=lambda part: part.area) for parts in inside if parts]

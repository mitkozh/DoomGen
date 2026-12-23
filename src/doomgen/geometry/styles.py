"""Geometry choices that can be saved with a map."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from typing import Annotated

import numpy as np
from shapely.geometry import Polygon

from doomgen.algorithms.partitions import Partition
from doomgen.algorithms.tessellation import clipped_voronoi_cells, lloyd_relax
from doomgen.geometry.base import Geometry
from doomgen.geometry.corners import CutCornerGeometry
from doomgen.geometry.polygon import PolygonGeometry
from doomgen.geometry.voronoi import VoronoiGeometry
from doomgen.shapes import Bounds, Region, polygons
from doomgen.storage import AtLeast, Storable

WALL_CELLS = 600
ROOM_CELLS = 8


@dataclass(frozen=True)
class GeometryStyle(Storable, is_base=True):
    """Settings from which a geometry engine is created."""

    @abstractmethod
    def create(self, bounds: Bounds | None, seed: int) -> Geometry:
        """Engine for a map with these bounds and seed."""


@dataclass(frozen=True)
class Exact(GeometryStyle):
    """Walls follow the requested outlines."""

    def create(self, bounds: Bounds | None, seed: int) -> Geometry:
        return PolygonGeometry(bounds)


@dataclass(frozen=True)
class CutCorners(GeometryStyle):
    """Walls follow the requested outlines, with slanted corners."""

    size: Annotated[float, AtLeast(1)] = 32

    def create(self, bounds: Bounds | None, seed: int) -> Geometry:
        return CutCornerGeometry(bounds, self.size)


@dataclass(frozen=True)
class Voronoi(GeometryStyle, Partition):
    """Seeded Voronoi cells, for irregular walls or for rooms in a `Rooms` layout."""

    cells: Annotated[int, AtLeast(4)] | None = None
    """More of them give walls with finer detail, or more rooms.

    Without a number, there are 600 for walls and 8 for rooms.
    """

    def create(self, bounds: Bounds | None, seed: int) -> Geometry:
        if bounds is None:
            raise ValueError("Voronoi geometry needs map bounds")
        return VoronoiGeometry(bounds, self.cells or WALL_CELLS, seed)

    def split(
        self, space: Region, gap: float, rng: np.random.Generator
    ) -> list[Polygon]:
        centers = lloyd_relax(space, self.cells or ROOM_CELLS, rng)
        cells = clipped_voronoi_cells(centers, space)
        return [piece for cell in cells for piece in polygons(cell)[:1]]

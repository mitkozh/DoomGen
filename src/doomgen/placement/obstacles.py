"""Obstacles that players can walk around, each in its own Voronoi cell.

They are at least `spacing` away from each other and from the walls. The sparse
generator of "Beyond Specialization: Robust Reinforcement Learning Navigation via
Procedural Map Generators" (arXiv:2605.02528) inspired this.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Annotated, TypeAlias

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import Point
from shapely.ops import unary_union

from doomgen.algorithms.tessellation import clipped_voronoi_cells, lloyd_relax
from doomgen.defaults import SPOT_SPACING
from doomgen.engine.limits import PLAYER_RADIUS
from doomgen.geometry.free_space import free_space
from doomgen.shapes import (
    XY,
    Region,
    as_polygon,
    circle,
    polygonal,
    polygons,
    rect,
    regular_polygon,
)
from doomgen.storage import Matches

MIN_SCALE = 0.5
"""How much obstacles may shrink to fit into their cell."""
MAX_ATTEMPTS = 10
BARS: dict[str, list[tuple[float, float, float, float]]] = {
    "box": [(0, 0, 1, 1)],
    "corner": [(0, -0.35, 1, 0.3), (-0.35, 0, 0.3, 1)],
    "cross": [(0, 0, 1, 0.3), (0, 0, 0.3, 1)],
}
"""Middle and size of the rectangles in an obstacle, as parts of the footprint."""

ObstacleKind: TypeAlias = Annotated[
    str,
    Matches(
        rf"{'|'.join(BARS)}|circle|poly([3-9]|[1-9][0-9]+)?",
        f"one of {', '.join(BARS)}, circle, or poly with a number of sides from 3",
    ),
]


class ObstaclePlacementError(RuntimeError):
    """Obstacles always blocked a way."""


def make_footprint(kind: str, center: XY, size: XY, angle: float = 0.0) -> Region:
    """A `box`, `corner`, `cross`, `circle`, or a `poly` with its number of sides.

    The last one is for example `poly6`.
    """
    x, y = center
    width, height = size
    radius = min(size) / 2
    if kind in BARS:
        bars = [
            rect(x + right * width, y + up * height, wide * width, high * height)
            for right, up, wide, high in BARS[kind]
        ]
        return as_polygon(affinity.rotate(unary_union(bars), angle, origin=center))
    if kind == "circle":
        return as_polygon(circle(x, y, radius))
    if match := re.fullmatch(r"poly(\d*)", kind):
        sides = int(match[1] or 6)
        return as_polygon(regular_polygon(x, y, radius, sides, rotation_deg=angle))
    raise ValueError(f"unknown kind of obstacle: {kind!r}")


@dataclass(frozen=True)
class ObstacleScatter:
    """Spreads obstacles over a region."""

    footprint: XY = (64, 64)
    kinds: tuple[str, ...] = ("box",)
    spacing: float = SPOT_SPACING
    rotate: bool = False
    clearance: float = PLAYER_RADIUS

    def place(
        self,
        region: Region,
        count: int,
        rng: np.random.Generator,
        keep_clear: Sequence[XY] = (),
    ) -> list[Region]:
        """Up to `count` outlines that leave a way to everywhere else."""
        space = polygonal(region.buffer(-self.spacing / 2, join_style="mitre"))
        if space.is_empty or count <= 0:
            return []
        for _ in range(MAX_ATTEMPTS):
            seeds = lloyd_relax(space, count, rng)
            cells = clipped_voronoi_cells(seeds, space)
            obstacles = [
                obstacle
                for seed, cell in zip(seeds.tolist(), cells, strict=True)
                if (obstacle := self._fill_cell(cell, tuple(seed), keep_clear, rng))
            ]
            if self._leaves_way(region, obstacles, keep_clear):
                return obstacles
        raise ObstaclePlacementError(f"{count} obstacles always block a way")

    def _fill_cell(
        self,
        cell: Region,
        seed: XY,
        keep_clear: Sequence[XY],
        rng: np.random.Generator,
    ) -> Region | None:
        """An obstacle inside `cell`, or None if there is no room for one."""
        allowed = polygonal(cell.buffer(-self.spacing / 2, join_style="mitre"))
        for point in keep_clear:
            around = Point(point).buffer(self.clearance + self.spacing / 2)
            allowed = polygonal(allowed.difference(around))
        if allowed.is_empty:
            return None

        kind = str(self.kinds[int(rng.integers(len(self.kinds)))])
        angle = float(rng.uniform(0, 180)) if self.rotate else 0.0
        room = allowed.buffer(0.5)
        for size in self._sizes():
            for center in (seed, _clearest_point(allowed)):
                obstacle = make_footprint(kind, center, size, angle)
                if not obstacle.is_empty and room.contains(obstacle):
                    return obstacle
        return None

    def _sizes(self) -> Iterator[XY]:
        """The footprint and smaller versions of it."""
        for scale in np.arange(1, MIN_SCALE - 0.01, -0.1).tolist():
            yield self.footprint[0] * scale, self.footprint[1] * scale

    def _leaves_way(
        self, region: Region, obstacles: Sequence[Region], keep_clear: Sequence[XY]
    ) -> bool:
        """Whether the free floor is as connected as without the obstacles."""
        before = free_space(region, self.clearance)
        free = free_space(region, self.clearance, obstacles)
        return len(polygons(free)) <= len(polygons(before)) and all(
            free.distance(Point(point)) < 1 for point in keep_clear
        )


def _clearest_point(region: Region) -> XY:
    """The point that is farthest from the edge."""
    radius = shapely.maximum_inscribed_circle(region, tolerance=1)
    x, y = radius.coords[0]
    return x, y

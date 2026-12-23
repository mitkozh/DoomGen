"""Free floor space: a region without what is too close to walls and obstacles."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator
from typing import Any, Protocol, TypeAlias

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from doomgen.geometry.layout import PolygonLayout
from doomgen.shapes import Region, polygonal


class HasPolygon(Protocol):
    polygon: Polygon


Obstacle: TypeAlias = BaseGeometry | HasPolygon


def outlines(obstacles: Iterable[Obstacle]) -> list[BaseGeometry]:
    """The space that each obstacle takes, without empty ones."""
    shapes = (
        obstacle if isinstance(obstacle, BaseGeometry) else obstacle.polygon
        for obstacle in obstacles
    )
    return [shape for shape in shapes if not shape.is_empty]


def free_space(
    region: Region, clearance: float, obstacles: Iterable[Obstacle] = ()
) -> Region:
    """Where a thing with the radius `clearance` touches no wall and no obstacle."""
    if region.is_empty:
        return Polygon()
    blocked = unary_union(outlines(obstacles))
    free = region.difference(blocked)
    if clearance > 0:
        walls = [*_edges(region), *_edges(blocked)]
        free = free.difference(_touching(walls, clearance))
    return polygonal(free, min_area=1.0)


def swept(shape: BaseGeometry, radius: float) -> Region:
    """What a thing with this radius covers if its middle goes everywhere in a shape."""
    return polygonal(shapely.union(shape, _touching(_edges(shape), radius)))


def _edges(shape: BaseGeometry) -> Iterator[NDArray[Any]]:
    """The lines around and in a shape, as rows of points."""
    for part in shapely.get_parts(shape):
        line = part.boundary if part.geom_type == "Polygon" else part
        for piece in shapely.get_parts(line):
            yield shapely.get_coordinates(piece)


def _touching(lines: Iterable[NDArray[Any]], radius: float) -> BaseGeometry:
    """Where things touch the lines; in Doom, all things are squares that never turn."""
    corners = radius * np.array([(-1, -1), (-1, 1), (1, 1), (1, -1)])
    swept = [
        np.concatenate([ends[:, None] + corners for ends in (line[:-1], line[1:])], 1)
        for line in lines
    ]
    if not swept:
        return Polygon()
    hulls = shapely.convex_hull(shapely.multipoints(np.concatenate(swept)))
    return shapely.union_all(hulls)


def walkable_space(
    layout: PolygonLayout,
    open_borders: Collection[frozenset[str]],
    clearance: float,
    areas: Collection[str] | None = None,
    obstacles: Iterable[Obstacle] = (),
) -> Region:
    """Where a thing with the radius `clearance` touches no wall of `areas`.

    Borders have walls unless their pair of areas is in `open_borders`.
    """
    regions = layout.regions()
    names = set(regions if areas is None else areas)
    walls = [
        layout.shared_boundary(*pair).buffer(0.5, cap_style="flat", join_style="mitre")
        for pair in layout.touching_pairs()
        if names.issuperset(pair) and frozenset(pair) not in open_borders
    ]
    floor = unary_union([regions[name] for name in regions if name in names])
    return free_space(polygonal(floor), clearance, [*walls, *obstacles])

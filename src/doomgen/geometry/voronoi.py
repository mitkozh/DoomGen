"""Geometry engine that builds irregular walls from Voronoi cells."""

from __future__ import annotations

from collections.abc import Sequence
from functools import cached_property
from typing import Any

import networkx as nx
import numpy as np
import shapely
from numpy.typing import NDArray
from scipy.spatial import Delaunay
from shapely.geometry import LineString, box
from shapely.ops import substring, unary_union
from shapely.strtree import STRtree

from doomgen.algorithms.tessellation import clipped_voronoi_cells, lloyd_relax
from doomgen.defaults import DOOR_DEPTH
from doomgen.engine.limits import PLAYER_RADIUS
from doomgen.geometry.base import Geometry
from doomgen.geometry.free_space import free_space
from doomgen.geometry.layout import PolygonLayout
from doomgen.geometry.routing import (
    PLAYER_DIAGONAL,
    CorridorRoute,
    contact,
    linking_part,
)
from doomgen.shapes import Bounds, Region, polygonal

MITRE_LIMIT = 1.5
"""Keeps right angles sharp. From 2 on, pointed corners would reach into `outline`."""


class VoronoiGeometry(Geometry):
    """Organic areas, winding corridors and doors made of whole cells."""

    def __init__(
        self,
        bounds: Bounds,
        cells: int = 600,
        seed: int = 0,
    ):
        frame = box(*bounds)
        self._centers = lloyd_relax(frame, cells, np.random.default_rng(seed))
        # Whole-unit corners keep neighbouring cells flush once written to a WAD.
        self._cells = shapely.transform(
            np.array(clipped_voronoi_cells(self._centers, frame)), np.round
        )

    def fit(
        self,
        outline: Region,
        fixed: Sequence[Region] = (),
        others: Sequence[Region] = (),
    ) -> Region:
        inside = self._centered_in(outline)
        if not inside.any():
            nearest = shapely.distance(self._cells, outline.representative_point())
            inside[nearest.argmin()] = True
        region = _make_flush(self._merge(inside), outline, fixed)
        return _keep_apart(region, outline, others)

    def route(
        self, layout: PolygonLayout, start: str, end: str, width: float
    ) -> CorridorRoute | None:
        others = layout.occupied(exclude=(start, end))
        is_free = shapely.area(shapely.intersection(self._cells, others)) <= 1
        regions = layout.region(start), layout.region(end)
        path = self._shortest_path(is_free, *map(self._centered_in, regions))
        if path is None:
            return None

        line = LineString(self._centers[path])
        passable = min(width / 2, 2 * PLAYER_RADIUS)
        near = shapely.distance(self._cells, line) < passable
        near |= shapely.distance(shapely.points(self._centers), line) < width / 2
        corridor = linking_part(self._merge(is_free & near), width, *regions)
        if corridor is None:
            return None
        return CorridorRoute(corridor, line, width, "cells")

    def doorway(
        self,
        layout: PolygonLayout,
        start: str,
        end: str,
        width: float,
        depth: float = DOOR_DEPTH,
    ) -> Region | None:
        boundary = layout.shared_boundary(start, end)
        if boundary.is_empty:
            return None

        wall = max(shapely.get_parts(boundary), key=lambda part: part.length)
        margin = max(0, (wall.length - width) / 2)
        opening = substring(wall, margin, wall.length - margin)
        strip = opening.buffer(depth, cap_style="flat")
        touching = shapely.area(shapely.intersection(self._cells, strip)) > 1
        cells = self._merge(touching)
        doors = [
            (area, other, polygonal(space.intersection(layout.region(area))))
            for space in (cells, strip)
            for area, other in ((start, end), (end, start))
        ]
        fitting = (found for found in doors if _can_pass(layout, *found))
        return next(fitting, doors[0])[-1]

    @cached_property
    def _pairs(self) -> NDArray[Any]:
        """The numbers of neighbouring cells."""
        triangles = Delaunay(self._centers).simplices
        return np.vstack(
            [triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]]
        )

    @cached_property
    def _steps(self) -> NDArray[Any]:
        """Lines between the centers of neighbouring cells."""
        lines: NDArray[Any] = shapely.linestrings(self._centers[self._pairs])
        return lines

    def _link_neighbours(self, is_free: NDArray[Any]) -> nx.Graph:
        """The free cells, linked where players fit between those that are taken."""
        taken = STRtree(self._cells[~is_free])
        narrow, _ = taken.query(self._steps, "dwithin", distance=PLAYER_RADIUS + 1)
        is_wide = is_free[self._pairs].all(axis=1)
        is_wide[narrow] = False
        lengths = shapely.length(self._steps[is_wide])
        graph = nx.Graph()
        graph.add_nodes_from(np.flatnonzero(is_free))
        graph.add_weighted_edges_from(
            zip(*self._pairs[is_wide].T, lengths, strict=True)
        )
        return graph

    def _shortest_path(
        self, is_free: NDArray[Any], starts: NDArray[Any], ends: NDArray[Any]
    ) -> list[int] | None:
        sources = np.flatnonzero(is_free & starts)
        if not sources.size:
            return None
        graph = self._link_neighbours(is_free)
        lengths, paths = nx.multi_source_dijkstra(graph, set(sources))
        reached = [cell for cell in np.flatnonzero(ends) if cell in paths]
        if not reached:
            return None
        path: list[int] = paths[min(reached, key=lengths.__getitem__)]
        return path

    def _centered_in(self, region: Region) -> NDArray[Any]:
        inside: NDArray[Any] = shapely.contains_xy(region, self._centers)
        return inside

    def _merge(self, selected: NDArray[Any]) -> Region:
        return polygonal(unary_union(self._cells[selected]))


def _can_pass(layout: PolygonLayout, area: str, end: str, door: Region) -> bool:
    """Whether players fit through a door that takes space from an area.

    They also have to fit through the borders between the area and all others.
    """
    rest = polygonal(layout.region(area).difference(door))
    if free_space(rest, PLAYER_RADIUS).is_empty:
        return False
    borders = [
        layout.shared_boundary(area, name) for name in layout.neighbours(area) - {end}
    ]
    return all(
        contact(door, region) >= PLAYER_DIAGONAL
        for region in (rest, layout.region(end))
    ) and all(
        border.difference(door.buffer(1)).length >= min(border.length, PLAYER_DIAGONAL)
        for border in borders
    )


def _make_flush(region: Region, outline: Region, fixed: Sequence[Region]) -> Region:
    """End `region` exactly where the `fixed` regions that `outline` borders begin."""
    neighbours = unary_union([other for other in fixed if other.touches(outline)])
    if neighbours.is_empty:
        return region
    gaps = shapely.get_parts(outline.difference(region))
    filled = [gap for gap in gaps if gap.intersects(neighbours)]
    return polygonal(unary_union([region.difference(neighbours), *filled]))


def _keep_apart(region: Region, outline: Region, others: Sequence[Region]) -> Region:
    """End halfway between `outline` and each of the others that it does not touch."""
    regions = np.array(others, dtype=object)
    margins = shapely.distance(regions, outline) / 2
    is_close = shapely.distance(regions, region) < margins * MITRE_LIMIT
    for other, margin in zip(regions[is_close], margins[is_close], strict=True):
        kept = other.buffer(margin, join_style="mitre", mitre_limit=MITRE_LIMIT)
        region = polygonal(region.difference(kept))
    return region

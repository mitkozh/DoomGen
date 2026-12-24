"""The exact space that areas and passages get."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import NamedTuple

import shapely
from shapely.ops import unary_union

from doomgen.construction.statements import Reservation
from doomgen.defaults import MARGIN
from doomgen.geometry.base import Geometry
from doomgen.geometry.carving import CarvedGeometry
from doomgen.geometry.layout import PolygonLayout
from doomgen.geometry.routing import CorridorRoute
from doomgen.geometry.styles import GeometryStyle
from doomgen.shapes import Bounds, Region, polygonal


class Cave(NamedTuple):
    """An area in the rock, which passages can open."""

    geometry: CarvedGeometry
    outline: Region


class Fitter:
    """Finds walls for areas, corridors and doors in the styles of a map."""

    def __init__(self, style: GeometryStyle, bounds: Bounds | None, seed: int):
        """Without `bounds`, there is a margin around all areas."""
        self.style = style
        self.cuts: list[Region] = []
        """Space that no area gets."""
        self._bounds = bounds
        self._seed = seed
        self._caves: dict[str, Cave] = {}
        self._geometries: dict[GeometryStyle, Geometry] = {}

    def fit(self, areas: Sequence[Reservation]) -> Iterator[tuple[Reservation, Region]]:
        """The space for every area, once all of them are known."""
        if self._bounds is None and areas:
            self._bounds = _find_bounds(areas)
        others = [area.outline for area in areas]
        fixed = [
            area.outline
            for area in areas
            if self._geometry(area.geometry).keeps_outlines
        ]
        for number, area in enumerate(areas):
            geometry = self._geometry(area.geometry)
            outline = area.outline
            if isinstance(geometry, CarvedGeometry):
                self._caves[area.name] = Cave(geometry, outline)
                outline = polygonal(outline.difference(unary_union(self.cuts)))
            region = geometry.fit(outline, fixed, others)
            others[number] = region
            yield area, region

    def route(
        self, layout: PolygonLayout, start: str, end: str, width: float
    ) -> CorridorRoute | None:
        """Corridor between two areas, or None if there is no way through.

        Caves open where it starts, so it can go through their rock.
        """
        caves = {
            name: cave for name, cave in self._caves.items() if name in (start, end)
        }
        free = layout.copy() if caves else layout
        for name, cave in caves.items():
            free.add(name, cave.outline)
        route = self._geometry(self.style).route(free, start, end, width)
        if route is None:
            return None
        for name, cave in caves.items():
            region = cave.geometry.open_towards(
                layout.region(name), free.region(name), route.polygon
            )
            layout.add(name, region)
        return route

    def doorway(
        self, layout: PolygonLayout, start: str, end: str, width: float, depth: float
    ) -> Region | None:
        """Door between two areas, or None if they do not touch."""
        return self._geometry(self.style).doorway(layout, start, end, width, depth)

    def _geometry(self, style: GeometryStyle) -> Geometry:
        if style not in self._geometries:
            self._geometries[style] = style.create(self._bounds, self._seed)
        return self._geometries[style]


def _find_bounds(areas: Sequence[Reservation]) -> Bounds:
    left, bottom, right, top = shapely.total_bounds([area.outline for area in areas])
    return (
        float(left - MARGIN),
        float(bottom - MARGIN),
        float(right + MARGIN),
        float(top + MARGIN),
    )

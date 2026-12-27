"""Walks between places on a site."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Collection
from functools import cached_property, lru_cache
from typing import TypeAlias

from shapely.ops import unary_union

from doomgen.construction.movement import Floor, Movement
from doomgen.construction.state import SiteState
from doomgen.engine.limits import PLAYER_RADIUS
from doomgen.geometry.free_space import swept, walkable_space
from doomgen.placement.nav_mesh import Jump, NavMesh, Stop, length_of
from doomgen.problems import UnknownName
from doomgen.shapes import XY, Region, overlap, polygonal

Place: TypeAlias = XY | str
"""A point, an area for its center, or a thing by its `tid` or kind."""


class Walks:
    """How far players walk, with every door open and nothing in their way."""

    def __init__(self, site: SiteState, movement: Movement):
        self._site = site
        self._movement = movement

    def center(self, area: str) -> XY:
        """The middle of an area, or a point nearby if that is outside."""
        region = self._site.plan.region(area)
        middle = region.centroid
        if not region.covers(middle):
            middle = region.representative_point()
        return middle.x, middle.y

    def locate(self, place: Place) -> XY:
        """Raises `UnknownName`."""
        if not isinstance(place, str):
            return place
        if place in self._site.plan:
            return self.center(place)
        thing = self._site.find_thing(place)
        if thing is None:
            raise UnknownName("place", place, self._site.plan.areas)
        return thing.x, thing.y

    def path(self, start: Place, end: Place) -> list[XY]:
        """The corners of a short walk, empty without a way."""
        return [corner for leg in self._legs(start, end) for corner in leg]

    def distance(self, start: Place, end: Place) -> float:
        """Length of a short walk, or infinity without a way."""
        legs = self._legs(start, end)
        return length_of(legs) if legs else math.inf

    @cached_property
    def space(self) -> Region:
        """Where players can stand, apart from things."""
        crossable = {
            frozenset((area, other))
            for area in self._site.plan.areas
            for other in self._movement.exits(area)
        }
        return walkable_space(self._site.plan.layout, crossable, PLAYER_RADIUS)

    def _legs(self, start: Place, end: Place) -> list[list[XY]]:
        return self._mesh.legs(self._stop(start), self._stop(end))

    def _stop(self, place: Place) -> Stop:
        is_area = isinstance(place, str) and place in self._site.plan
        return Stop(self.locate(place), any_floor=is_area)

    @cached_property
    def _mesh(self) -> NavMesh[Floor]:
        layout = self._site.plan.layout
        regions = layout.regions()
        floors = [floor for floor in self._movement.floors if floor.area in regions]
        jumps = [
            Jump(floor, self.center(way.end))
            for way in self._site.ways
            if way.ignores_height and not layout.are_touching(way.start, way.end)
            for floor in floors
            if floor.area == way.start
        ]
        steps = set(self._movement.steps)
        return NavMesh(
            self.space,
            {floor: regions[floor.area] for floor in floors},
            steps,
            jumps,
            self._find_ledges(steps),
        )

    def _find_ledges(
        self, steps: Collection[tuple[Floor, Floor]]
    ) -> dict[Floor, Region]:
        """Where players would touch a floor that they can only jump down from."""
        layout = self._site.plan.layout
        found: defaultdict[Floor, list[Region]] = defaultdict(list)
        ways_in = {(start, end.area) for start, end in steps}
        for upper, lower in steps:
            if (lower, upper.area) not in ways_in:
                border = layout.shared_boundary(upper.area, lower.area)
                if not border.is_empty:
                    found[lower].append(swept(border, PLAYER_RADIUS))
        return {
            floor: overlap(layout.region(floor.area), polygonal(unary_union(strips)))
            for floor, strips in found.items()
        }


@lru_cache(maxsize=1)
def find_walks(site: SiteState, movement: Movement) -> Walks:
    """Walks on a site. They are only worked out again if the movement changed."""
    return Walks(site, movement)

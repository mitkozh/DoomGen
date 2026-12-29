"""Answers to questions about a map, such as how far apart two places are."""

from __future__ import annotations

import math
from collections.abc import Collection, Iterable
from functools import cached_property
from typing import Any

import networkx as nx

from doomgen.algorithms.randomness import stable_rng
from doomgen.construction.areas import names_in
from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import Movement
from doomgen.defaults import SPOT_SPACING
from doomgen.engine.limits import PLAYER_RADIUS
from doomgen.map.description import Description
from doomgen.map.drawing import draw
from doomgen.map.marks import Mark
from doomgen.map.summary import summarize
from doomgen.placement.nav_graph import build_nav_graph
from doomgen.placement.sight import Block, Gap, Sightlines
from doomgen.placement.spots import random_spots, relaxed_spots
from doomgen.placement.walks import Place, Walks
from doomgen.problems import UnknownName
from doomgen.shapes import XY, Region, polygonal
from doomgen.wad.formats.text import BLOCKS_SIGHT


class MapPlan:
    """Where everything on a map is and how players get there.

    The same question always has the same answer. Distances and paths assume that
    every door gets opened.
    """

    def __init__(self, site: FinishedSite, movement: Movement):
        self._site = site
        self._movement = movement
        self._walks = Walks(site, movement)

    @property
    def areas(self) -> tuple[str, ...]:
        """Names of all areas that have space, also those that parts create."""
        return tuple(self._site.plan.layout.regions())

    def region(self, area: str) -> Region:
        """The space that is left of an area."""
        self._check_area(area)
        return self._site.plan.region(area)

    def center(self, area: str) -> XY:
        """The middle of an area, or a point nearby if that is outside.

        Raises `ValueError` if nothing is left of it.
        """
        if self.region(area).is_empty:
            raise ValueError(f"area {area!r} has no space")
        return self._walks.center(area)

    def area_at(self, x: float, y: float) -> str | None:
        return self._site.plan.layout.area_at(x, y)

    def touch(self, first: str, second: str) -> bool:
        """Whether two areas share a wall or an opening."""
        self._check_area(first, second)
        return self._site.plan.layout.are_touching(first, second)

    def neighbours(self, area: str) -> tuple[str, ...]:
        """The areas to which players get from this one without crossing another."""
        self._check_area(area)
        return self._movement.exits(area)

    def reachable(self, start: str) -> frozenset[str]:
        """The areas that somebody gets to with the keys and switches on the way.

        Returns areas reachable on every skill. Numbered players start together
        in cooperative mode. Where keys differ in single-player mode, player one
        also has to get there alone. A deathmatch start uses deathmatch keys. An
        area starts one explorer in the map's mode.
        """
        if start in self._site.plan:
            return self._movement.explore(start)
        self._walks.locate(start)
        outcomes = self._movement.player_outcomes(start)
        if not outcomes:
            raise ValueError(f"{start!r} is not a player start in an area")
        return frozenset.intersection(*(player.areas for player in outcomes))

    def path(self, start: Place, end: Place) -> list[XY]:
        """The corners of a short walk, empty without a way.

        Teleporters are used if they are on the way.
        """
        return self._walks.path(start, end)

    def distance(self, start: Place, end: Place) -> float:
        """Length of a short walk, or infinity without a way."""
        return self._walks.distance(start, end)

    def can_see(self, start: Place, end: Place) -> bool:
        """Whether players at two places see each other before anything moves.

        In areas with a bridge, they stand below it.
        """
        points = self._walks.locate(start), self._walks.locate(end)
        areas = [self.area_at(*point) for point in points]
        if None in areas:
            return False
        floors = [self._site.plan.config(area).floor for area in areas if area]
        return self._sightlines.is_clear(*points, *floors)

    def spots(
        self,
        area: str,
        count: int,
        *,
        spacing: float = SPOT_SPACING,
        clearance: float = PLAYER_RADIUS,
        key: str = "",
    ) -> list[XY]:
        """Up to `count` random spots, clear of walls and all things.

        They are `spacing` apart if there is room. A different `key` gives other
        spots.
        """
        self._check_area(area)
        # Rounding a spot moves it by up to half a unit.
        spots = random_spots(
            self._site.free_space(area, clearance + 1),
            count,
            spacing=spacing,
            clearance=clearance + 1,
            rng=stable_rng(self._site.seed, "spots", area, key),
        )
        return [(round(x), round(y)) for x, y in spots]

    def spawn_pairs(
        self, area: str, count: int, min_distance: float, *, key: str = ""
    ) -> list[tuple[XY, XY]]:
        """Up to `count` pairs of spots with a walk of `min_distance` in between.

        Every spot is in one pair only.
        """
        spots = self.spots(area, max(32, 4 * count), key=f"{key} pairs")
        pairs: list[tuple[XY, XY]] = []
        while spots and len(pairs) < count:
            start = spots.pop(0)
            for end in spots:
                if min_distance <= self.distance(start, end) < math.inf:
                    pairs.append((start, end))
                    spots.remove(end)
                    break
        return pairs

    def nav_graph(
        self, areas: str | Collection[str] = (), spacing: float = SPOT_SPACING
    ) -> nx.Graph:
        """Spots all over the floor, with edges where players walk straight ahead.

        Nodes have a `position` and an `area`, edges their length as `weight`.
        Without `areas`, it covers all of them.
        """
        names = names_in(areas) or self.areas
        self._check_area(*names)
        places = [
            (spot, area)
            for area in names
            for spot in relaxed_spots(
                self.walkable(area),
                spacing=spacing,
                clearance=0,
                rng=stable_rng(self._site.seed, "graph", area),
            )
        ]
        return build_nav_graph(self._walks.space, places)

    def walkable(self, area: str) -> Region:
        """Where players can stand in an area."""
        return polygonal(self._walks.space.intersection(self.region(area)))

    def describe(self, *, details: bool = True) -> dict[str, Any]:
        """Everything about the map as plain data, which can be saved as JSON.

        Points are given as `[x, y]`. Things that players start at have walking
        `distances` to all areas in reach. The `variables` are the global ones of
        scripts, of which ViZDoom shows number 1 to 60 as `USER1` to `USER60`.

        Without `details` it is much faster for large maps. Then it leaves out the
        `sightlines`, the `distances` and the `walkable_size` of areas.
        """
        description = Description(self._site, self._movement, self)
        return description.full() if details else description.overview()

    @property
    def variables(self) -> dict[str, int]:
        """The number of every global script variable."""
        return self._site.scripts.global_variables

    def to_svg(self, marks: Iterable[Mark] = ()) -> str:
        """A picture of the map from above."""
        blocks = [block.outline.exterior for block in self._site.polyobjects]
        walls = *map(self._site.walls, self.areas), *blocks
        return draw(self.describe(details=False), walls, marks)

    def _repr_svg_(self) -> str:
        """What notebooks show."""
        return self.to_svg()

    def __str__(self) -> str:
        """A summary, for people and language models."""
        return summarize(self.describe(details=False))

    def _check_area(self, *names: str) -> None:
        for name in names:
            if name not in self._site.plan:
                raise UnknownName("area", name, self._site.plan.areas)

    @cached_property
    def _sightlines(self) -> Sightlines:
        blocks = [
            Block(self._site.plan.region(slab.area), slab.bottom, slab.top)
            for slab in self._site.slabs
            if slab.is_solid
        ]
        return Sightlines(self._site.plan.layout.edges(), self._find_gap, blocks)

    def _find_gap(self, start: str, end: str) -> Gap | None:
        """The opening between two areas, or None if nobody sees through it."""
        link = self._site.plan.connections.get(frozenset((start, end)))
        if link is None or self._site.plan.has_line_key(link, (BLOCKS_SIGHT,)):
            return None
        first, second = self._site.plan.config(start), self._site.plan.config(end)
        return Gap(max(first.floor, second.floor), min(first.ceiling, second.ceiling))

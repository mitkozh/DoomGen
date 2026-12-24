"""The space in which players can walk around freely."""

from __future__ import annotations

from collections.abc import Collection, Sequence

from shapely.geometry.base import BaseGeometry

from doomgen.construction.conditions import Place
from doomgen.construction.plan import FloorPlan
from doomgen.engine.limits import PLAYER_RADIUS
from doomgen.geometry.free_space import walkable_space
from doomgen.shapes import Region, polygonal, polygons


class Footing:
    """Divides areas into pieces, between which players are too wide to pass."""

    def __init__(
        self,
        plan: FloorPlan,
        pairs: Collection[frozenset[str]],
        obstacles: Sequence[Region],
    ):
        """`pairs` are the areas between which players get somehow."""
        self._plan = plan
        self._pairs = pairs
        self._obstacles = obstacles
        self._floors: dict[float, Region] = {}
        self._pieces: dict[str, list[Region]] = {}
        self._crossings: dict[tuple[Place, str], list[Place]] = {}

    def floor(self, radius: float) -> Region:
        """Where something with this radius fits between the walls."""
        if radius not in self._floors:
            self._floors[radius] = walkable_space(
                self._plan.layout, self._pairs, radius, obstacles=self._obstacles
            )
        return self._floors[radius]

    def places(self, area: str) -> list[Place]:
        return [Place(area, number) for number in range(len(self._pieces_of(area)))]

    def place_at(self, area: str, where: BaseGeometry) -> Place:
        """The piece of an area that is closest to something."""
        distances = [piece.distance(where) for piece in self._pieces_of(area)]
        return Place(area, distances.index(min(distances)))

    def places_near(self, area: str, where: BaseGeometry) -> set[Place]:
        """The pieces of an area from which players touch something."""
        distances = [piece.distance(where) for piece in self._pieces_of(area)]
        reach = min(distances) + PLAYER_RADIUS
        return {
            Place(area, number)
            for number, distance in enumerate(distances)
            if distance <= reach
        }

    def across(self, place: Place, area: str) -> list[Place]:
        """The pieces of another area that a piece leads to."""
        pair = place, area
        if pair not in self._crossings:
            piece = self._pieces_of(place.area)[place.piece]
            self._crossings[pair] = [
                other
                for other in self.places(area)
                if piece.distance(self._pieces_of(area)[other.piece]) < 1
            ]
        return self._crossings[pair]

    def _pieces_of(self, area: str) -> list[Region]:
        if area not in self._pieces:
            region = self._plan.region(area)
            space = polygonal(self.floor(PLAYER_RADIUS).intersection(region))
            self._pieces[area] = [*polygons(space)] or [region]
        return self._pieces[area]

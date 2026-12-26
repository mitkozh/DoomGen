"""Actors and items."""

from __future__ import annotations

import itertools
import math
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Annotated, Any, Self, TypeAlias

import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union

from doomgen.algorithms.randomness import stable_rng
from doomgen.algorithms.sampling import DartThrowing, Sampling
from doomgen.construction.areas import Angle, Name, Names, Tag, ThingKind, names_in
from doomgen.construction.site import Site
from doomgen.defaults import FAR, SPOT_SPACING
from doomgen.engine.actions import Action
from doomgen.engine.limits import PLAYER_RADIUS, Count, Distance, Height
from doomgen.engine.things import ALL_SKILLS, ThingFlags, ThingType
from doomgen.parts.base import Part, Turn
from doomgen.placement.spots import random_spots
from doomgen.placement.walks import find_walks
from doomgen.problems import UnknownName
from doomgen.shapes import XY, Region, circle, polygonal
from doomgen.storage import Change, Known, Role
from doomgen.wad.formats.text import EXTRA_FIELDS

WALL_STRIP = 8
"""How much further from the wall than possible things still stand at it."""
CANDIDATES = 8
"""Random spots to choose one from that is far enough away."""

ThingFields: TypeAlias = Annotated[
    Mapping[str, Any], Known("ThingFields", EXTRA_FIELDS["thing"])
]


@dataclass(frozen=True)
class Thing(Part):
    """An actor or item, given as a `ThingType` name, class name or editor number.

    An action takes the place of the thing's own arguments.
    """

    kind: ThingKind
    x: float
    y: float
    angle: Angle = 0
    flags: ThingFlags = ALL_SKILLS
    tid: Tag = 0
    height: Height = 0
    action: Action | None = None
    args: tuple[int, ...] = ()
    extra: ThingFields = field(default_factory=dict)
    """Fields that only text maps (UDMF) have."""

    def shape(self, site: Site) -> None:
        site.place(
            self,
            self.kind,
            self.x,
            self.y,
            angle=self.angle,
            flags=self.flags,
            tid=self.tid,
            height=self.height,
            action=self.action,
            args=self.args,
            extra=self.extra,
        )

    def changed(self, change: Change) -> Self:
        x, y = change(Role.POINT, (self.x, self.y))
        return replace(super().changed(change), x=x, y=y)

    def __str__(self) -> str:
        return f"Thing {self.kind} at ({self.x:g}, {self.y:g})"


@dataclass(frozen=True)
class Spread(Part, is_base=True):
    """Goes to spots that the seed picks, clear of walls and other things."""

    spacing: Distance = field(default=SPOT_SPACING, kw_only=True)
    """Distance to aim for; they get closer if there is no room."""
    far_from: Name | None = field(default=None, kw_only=True)
    """A player start, another thing or an area from which it is a long walk."""
    near: Name | None = field(default=None, kw_only=True)
    """A player start or another thing that has to be close, in a straight line."""
    distance: Distance = field(default=FAR, kw_only=True)
    """The shortest walk from `far_from`, or how far `near` may be away."""
    at_walls: bool = field(default=False, kw_only=True)
    sampling: Sampling = field(default=DartThrowing(), kw_only=True)
    """The algorithm that picks the spots."""

    @property
    def turn(self) -> Turn:
        return Turn.AFTER_STARTS if self.far_from or self.near else Turn.FIRST

    def find_spots(
        self,
        site: Site,
        areas: Sequence[str],
        count: int,
        radius: float,
        rng: np.random.Generator,
        may_overlap: bool = False,
    ) -> list[XY]:
        """Up to `count` spots for things with a radius that players can walk around."""
        # Rounding a spot moves it by up to half a unit.
        clearance = max(radius, PLAYER_RADIUS) + 1
        free = unary_union(
            [site.free_space(area, clearance, over_spots=may_overlap) for area in areas]
        )
        if self.at_walls:
            walls = unary_union([site.walls(area) for area in areas])
            free = free.intersection(walls.buffer(clearance + WALL_STRIP))
        if self.near:
            free = free.intersection(self._surroundings(site, self.near))
        spots = random_spots(
            polygonal(free),
            count if self.far_from is None else CANDIDATES * count,
            spacing=self.spacing,
            clearance=0 if may_overlap else clearance,
            rng=rng,
            sampling=self.sampling,
        )
        found: list[XY] = [(round(x), round(y)) for x, y in spots]
        return [*itertools.islice(self._keep_far(site, found), count)]

    def explain(self, found: int, count: int) -> str:
        """The message if there are too few spots."""
        place = ""
        if self.far_from:
            place = f" at least {self.distance:g} from {self.far_from}"
        elif self.near:
            place = f" at most {self.distance:g} from {self.near}"
        return f"found room for only {found} of {count}{place}"

    def _surroundings(self, site: Site, name: str) -> Region:
        """The space around a thing in which the spots have to be."""
        thing = site.find_thing(name)
        if thing is None:
            hint = "Use the kind or `tid` of a thing on the map."
            site.error(self, f"there is no thing {name!r}", hint)
            return Polygon()
        return circle(thing.x, thing.y, self.distance)

    def _keep_far(self, site: Site, spots: Sequence[XY]) -> Iterator[XY]:
        """The spots with a long enough walk from `far_from`."""
        if self.far_from is None:
            yield from spots
            return
        walks = find_walks(site, site.movement)
        try:
            start = walks.locate(self.far_from)
        except UnknownName as error:
            site.error(self, error.message, error.hint)
            return
        for spot in spots:
            if self.distance <= walks.distance(start, spot) < math.inf:
                yield spot


@dataclass(frozen=True)
class ScatteredThings(Spread):
    """Spreads things of one kind over an area, or over several together."""

    kind: ThingKind
    area: Names
    count: Count = 1
    angle: Angle | None = None
    """Every thing faces a random way without it."""
    flags: ThingFlags = ALL_SKILLS
    tid: Tag = 0
    action: Action | None = None
    args: tuple[int, ...] = ()

    def populate(self, site: Site) -> None:
        number = site.find_number(self, self.kind)
        areas = site.find_areas(self, self.area)
        if not areas or number is None:
            return
        rng = stable_rng(site.seed, "things", self.area, number, self.tid)
        placed = self.scatter(self, site, areas, rng)
        if placed < self.count:
            site.warn(self, self.explain(placed, self.count))

    def scatter(
        self, part: Part, site: Site, areas: Sequence[str], rng: np.random.Generator
    ) -> int:
        """Place things for a part as far as there is room; returns how many."""
        radius = site.resources.things.find(self.kind).radius
        spots = self.find_spots(site, areas, self.count, radius, rng)
        for x, y in spots:
            angle = 45 * int(rng.integers(8)) if self.angle is None else self.angle
            site.place(
                part,
                self.kind,
                x,
                y,
                angle=angle,
                flags=self.flags,
                tid=self.tid,
                action=self.action,
                args=self.args,
            )
        return len(spots)

    def __str__(self) -> str:
        return f"ScatteredThings {self.kind} in {_describe(self.area)}"


@dataclass(frozen=True)
class SpawnSpots(Spread):
    """Spots in an area, or in several together, where scripts let things appear.

    Their ids are numbers in a row. For the `tid` `spots`, scripts can use
    `TID_SPOTS + Random(0, TID_SPOTS_COUNT - 1)`. Several with the same `tid`
    continue its row.
    """

    area: Names
    count: Count
    tid: Tag
    """The id of the first one."""
    kinds: tuple[str | int, ...] = ()
    """What appears there and has to fit; without any, only players do."""
    may_overlap: bool = False
    """Whether only one spot at a time has room, also among those of other parts."""

    def populate(self, site: Site) -> None:
        actors = [site.find_actor(self, kind) for kind in self.kinds]
        areas = site.find_areas(self, self.area)
        if not areas:
            return
        radius = max((actor.radius for actor in actors if actor), default=PLAYER_RADIUS)
        rng = stable_rng(site.seed, "spawn spots", self.area, self.tid)
        spots = self.find_spots(site, areas, self.count, radius, rng, self.may_overlap)
        if len(spots) < self.count:
            site.error(self, self.explain(len(spots), self.count))
        for x, y in spots:
            site.place(self, ThingType.MAP_SPOT, x, y, tid=self.tid, in_row=True)

    def __str__(self) -> str:
        return f"SpawnSpots {self.tid} in {_describe(self.area)}"


def _describe(area: str | tuple[str, ...]) -> str:
    names = names_in(area)
    return names[0] if len(names) == 1 else f"{len(names)} areas"

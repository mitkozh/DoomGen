"""Everything on a map under construction, to look at."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from doomgen.construction.areas import Tag, names_in
from doomgen.construction.borders import Border
from doomgen.construction.closets import Closet
from doomgen.construction.motions import Heights, Level
from doomgen.construction.plan import FloorPlan
from doomgen.construction.polyobjects import Polyobject
from doomgen.construction.portals import Portal
from doomgen.construction.slabs import Slab
from doomgen.construction.statements import (
    AreaMotion,
    PlacedThing,
    Reservation,
    Walk,
    Way,
)
from doomgen.engine.actions import Action, Trigger
from doomgen.engine.engines import Engine
from doomgen.engine.things import ThingType
from doomgen.geometry.free_space import free_space
from doomgen.problems import Owner, ProblemLog, UnknownName, did_you_mean
from doomgen.scripts.acs import ACSBuilder
from doomgen.shapes import XY, Region, polygonal
from doomgen.wad.formats import MapFormat
from doomgen.wad.info import MapInfo
from doomgen.wad.resources import Resources


@dataclass(eq=False)
class SiteState:
    """What parts have put on a map so far, and answers that follow from it.

    Nothing is remembered between questions, so every answer is up to date.
    """

    plan: FloorPlan
    name: str = "MAP01"
    seed: int = 0
    engine: Engine = Engine.VIZDOOM
    info: MapInfo | None = None
    resources: Resources = field(default_factory=Resources)
    chosen_format: MapFormat | None = None
    """Without one, the map gets the simplest that can store it."""
    problems: ProblemLog = field(default_factory=ProblemLog)
    scripts: ACSBuilder = field(default_factory=ACSBuilder)
    owners: dict[str, Owner] = field(default_factory=dict)
    """The parts that areas come from."""
    groups: dict[str, list[str]] = field(default_factory=dict)
    """Areas that can be named together."""
    areas: list[Reservation] = field(default_factory=list)
    walks: list[Walk] = field(default_factory=list)
    ways: list[Way] = field(default_factory=list)
    motions: list[AreaMotion] = field(default_factory=list)
    waiting: dict[str, Owner] = field(default_factory=dict)
    """The areas that something else has to move, and the parts they are for."""
    things: list[PlacedThing] = field(default_factory=list)
    rows: Counter[Tag] = field(default_factory=Counter)
    """How many things have ids one after the other, by the first id."""
    closets: list[Closet] = field(default_factory=list)
    """What needs a room outside of the map."""

    @property
    def line_actions(self) -> list[tuple[Owner, Action, Trigger]]:
        """All actions of lines, with what starts them."""
        borders = [
            (line.owner, line.border.action, line.border.trigger)
            for line in self.plan.borders
        ]
        closets = [
            (closet.owner, action, trigger)
            for closet in self.closets
            for action, trigger in closet.line_actions
        ]
        return [
            (owner, action, trigger)
            for owner, action, trigger in borders + closets
            if action
        ]

    @property
    def actions(self) -> list[tuple[Owner, Action]]:
        """All actions of lines and things."""
        lines = [(owner, action) for owner, action, _ in self.line_actions]
        things = [(thing.owner, thing.action) for thing in self.things if thing.action]
        return lines + things

    @property
    def polyobjects(self) -> list[Polyobject]:
        return [found for found in self.closets if isinstance(found, Polyobject)]

    @property
    def slabs(self) -> list[Slab]:
        return [found for found in self.closets if isinstance(found, Slab)]

    @property
    def portals(self) -> list[Portal]:
        return [found for found in self.closets if isinstance(found, Portal)]

    @property
    def starts(self) -> list[XY]:
        """Where players enter the map together.

        Starts for deathmatch only count if there are no others.
        """
        starts = [thing for thing in self.things if thing.is_start]
        together = [
            thing for thing in starts if thing.number != ThingType.DEATHMATCH_START
        ]
        return [(thing.x, thing.y) for thing in together or starts]

    @property
    def obstacles(self) -> list[Region]:
        """What takes space in the areas."""
        return self._obstacles()

    def _obstacles(self, *, over_spots: bool = False) -> list[Region]:
        things = [
            thing.polygon
            for thing in self.things
            if not (over_spots and thing.number == ThingType.MAP_SPOT)
        ]
        return things + [block.outline for block in self.polyobjects]

    def error(self, part: Owner, message: str, hint: str = "") -> None:
        """Report something that makes the map unusable."""
        self.problems.error(part, message, hint)

    def warn(self, part: Owner, message: str, hint: str = "") -> None:
        self.problems.warn(part, message, hint)

    def find_thing(self, name: Tag) -> PlacedThing | None:
        """The first thing with this `tid` or of this kind."""
        try:
            number = self.resources.things.number(name)
        except UnknownName:
            number = None
        for thing in self.things:
            if name == thing.tid or thing.number == number:
                return thing
        return None

    def has_space(self, part: Owner, *names: str) -> bool:
        """Whether `part` can use these areas; reports those that it cannot."""
        unknown = [name for name in names if name not in self.plan]
        for name in unknown:
            hint = did_you_mean(name, [*self.plan.areas, *self.groups])
            self.error(part, f"there is no area {name!r}", hint)
        if unknown:
            return False
        covered = [name for name in names if self.plan.region(name).is_empty]
        for name in covered:
            self.error(part, f"area {name!r} has no space")
        return not covered

    def find_areas(self, part: Owner, names: str | Iterable[str]) -> tuple[str, ...]:
        """All areas with these names and in these groups, without repeats.

        Reports what `part` cannot use, and gives none then. Areas of a group that
        have no space are left out.
        """
        names = names_in(names)
        single = [name for name in names if name not in self.groups]
        if not self.has_space(part, *single):
            return ()
        found = {
            area: None
            for name in names
            for area in self.groups.get(name, [name])
            if not self.plan.region(area).is_empty
        }
        if names and not found:
            self.error(part, f"{' and '.join(map(repr, names))} has no space")
        return tuple(found)

    def storeys(self, area: str) -> tuple[str, ...]:
        """An area with all that portals join to it, from the lowest up."""
        above = {portal.lower: portal.upper for portal in self.portals}
        below = {upper: lower for lower, upper in above.items()}
        found = [area]
        while (lower := below.get(found[0])) and lower not in found:
            found.insert(0, lower)
        while (upper := above.get(found[-1])) and upper not in found:
            found.append(upper)
        return tuple(found)

    def levels(self, area: str) -> tuple[Level, ...]:
        """The floors of an area before anything moves, from the lowest up.

        Areas that portals join have the floor of the lowest and the ceiling of the
        highest one.
        """
        storeys = self.storeys(area)
        floor = self.plan.config(storeys[0]).floor
        ceiling = self.plan.config(storeys[-1]).ceiling
        slabs = sorted(
            (slab.bottom, slab.top)
            for slab in self.slabs
            if slab.area == area and slab.is_solid
        )
        floors = [floor, *(top for _, top in slabs)]
        ceilings = [*(bottom for bottom, _ in slabs), ceiling]
        return tuple(
            Level(Heights(floor, floor), ceiling)
            for floor, ceiling in zip(floors, ceilings, strict=True)
        )

    def free_space(
        self, area: str, clearance: float, *, over_spots: bool = False
    ) -> Region:
        """Where things with the radius `clearance` fit in an area.

        They may stick out of it where the floor goes on in the next area.
        With `over_spots`, the spots on the map take no space.
        """
        region = self.plan.region(area)
        beyond = [self.plan.region(other) for other in self._same_floor(area)]
        space = polygonal(unary_union([region, *beyond]))
        inside = region.buffer(-1) if beyond else region
        free = free_space(space, clearance, self._obstacles(over_spots=over_spots))
        return polygonal(free.intersection(inside))

    def _same_floor(self, area: str) -> Iterator[str]:
        """The next areas where nothing changes for things, which also never move."""
        moving = self.waiting.keys() | {motion.area for motion in self.motions}
        here = self.plan.config(area)
        if here.tag or area in moving:
            return
        for pair, link in self.plan.connections.items():
            if area not in pair or link.border != Border(trigger=link.border.trigger):
                continue
            [other] = pair - {area}
            there = self.plan.config(other)
            if (
                not (there.tag or other in moving)
                and here.floor == there.floor
                and here.ceiling <= there.ceiling
                and len(self.levels(other)) == 1
            ):
                yield other

    def walls(self, area: str) -> BaseGeometry:
        """The edge of an area without the borders that players see through."""
        edge = self.plan.region(area).boundary
        openings = [
            self.plan.border(link.start, link.end)
            for pair, link in self.plan.connections.items()
            if area in pair
        ]
        return edge.difference(unary_union(openings).buffer(0.5))

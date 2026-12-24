"""What is on a map, as plain data that can be saved as JSON."""

from __future__ import annotations

import itertools
import math
from collections import defaultdict
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any, TypeAlias

import shapely
from shapely.geometry import Point

from doomgen.construction.areas import AreaConfig
from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import Movement
from doomgen.construction.plan import Connection
from doomgen.construction.statements import PlacedThing
from doomgen.engine.actions import IdKind
from doomgen.engine.sectors import sector_damage
from doomgen.shapes import XY, polygons
from doomgen.storage import dump

if TYPE_CHECKING:
    from doomgen.map.plan import MapPlan

Json: TypeAlias = dict[str, Any]


class Description:
    """Collects what agents, rewards and language models may want to know."""

    def __init__(self, site: FinishedSite, movement: Movement, plan: MapPlan):
        self._site = site
        self._movement = movement
        self._plan = plan
        self._needs: defaultdict[str, list[list[Json]]] = defaultdict(list)
        for motion in movement.motions:
            needs = [{**dump(need), "text": str(need)} for need in motion.needs]
            self._needs[motion.area].append(needs)

    def overview(self) -> Json:
        """All but the details, which take long to find on a large map."""
        return {
            "format": self._site.format.name,
            "seed": self._site.seed,
            "bounds": self._bounds(),
            "areas": {name: self._area(name) for name in self._plan.areas},
            "connections": list(self._connections()),
            "jumps": [
                [way.start, way.end] for way in self._site.ways if way.ignores_height
            ],
            "things": [self._thing(thing) for thing in self._site.things],
            "progress": list(self._progress()),
            "numbers": {
                kind.name.lower(): self._site.numbers[kind].names for kind in IdKind
            },
            "variables": self._plan.variables,
        }

    def full(self) -> Json:
        """Everything, with what players see and how far they walk."""
        found = self.overview()
        for name, area in found["areas"].items():
            area["walkable_size"] = round(self._plan.walkable(name).area)
        for thing, placed in zip(found["things"], self._site.things, strict=True):
            if placed.is_start:
                thing["distances"] = self._distances((placed.x, placed.y))
        found["sightlines"] = [
            [start, end]
            for start, end in itertools.combinations(self._plan.areas, 2)
            if self._plan.can_see(start, end)
        ]
        return found

    def _distances(self, spot: XY) -> dict[str, int]:
        """How far players walk from a spot to every area that they get to."""
        distances = {name: self._plan.distance(spot, name) for name in self._plan.areas}
        return {
            name: round(distance)
            for name, distance in distances.items()
            if distance < math.inf
        }

    def _connections(self) -> Iterator[Json]:
        plan = self._site.plan
        blocked = plan.blocked
        for pair, link in plan.connections.items():
            if link.border.is_walkable and pair not in blocked:
                yield _connection(link)

    def _bounds(self) -> list[int]:
        """The edges of the space that areas take: left, bottom, right and top."""
        regions = [self._plan.region(name) for name in self._plan.areas]
        return [round(edge) for edge in shapely.total_bounds(regions or [Point(0, 0)])]

    def _area(self, name: str) -> Json:
        config = self._site.plan.config(name)
        region = self._plan.region(name)
        levels = self._site.levels(name)
        return {
            "part": str(self._site.owners[name]),
            "polygons": [
                [_points(ring) for ring in (polygon.exterior, *polygon.interiors)]
                for polygon in polygons(region.simplify(0))
            ],
            "center": _points([self._plan.center(name)])[0],
            "size": round(region.area),
            "floors": [int(level.floor.lowest) for level in levels],
            "ceiling": config.ceiling,
            "light": config.style.light_level,
            "damage": _damage(config),
            "tag": config.tag,
            "needs": self._needs[name],
            "is_reachable": name in self._movement.findings.areas,
        }

    def _thing(self, thing: PlacedThing) -> Json:
        spot = thing.x, thing.y
        return {
            "kind": self._site.resources.things.name(thing.number),
            "group": "Start" if thing.is_start else thing.actor.group,
            "position": _points([spot])[0],
            "angle": thing.angle,
            "area": self._plan.area_at(*spot),
            "tid": self._site.numbers[IdKind.THING][thing.tid] + thing.tid_offset,
        }

    def _progress(self) -> Iterator[Json]:
        """What players get to one after the other, with all that they found before."""
        rounds = self._movement.rounds()
        for previous, found in itertools.pairwise(rounds):
            step = {
                "areas": found.areas - previous.areas,
                "keys": found.keys - previous.keys,
                "tags": {action.tag for action in found.started - previous.started},
            }
            if any(step.values()):
                yield {kind: sorted(new, key=str) for kind, new in step.items()}


def _connection(link: Connection) -> Json:
    action = link.border.action
    return {
        "areas": [link.start, link.end],
        "action": action.name if action else None,
        "lock": action.lock if action else 0,
    }


def _damage(config: AreaConfig) -> int:
    """Health that players lose every time."""
    if config.damage:
        return config.damage.amount
    return sector_damage(config.type)


def _points(ring: Any) -> list[list[int]]:
    coords = getattr(ring, "coords", ring)
    return [[round(x), round(y)] for x, y in coords]

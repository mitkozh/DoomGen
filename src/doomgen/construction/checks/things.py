"""Checks on actors and items."""

from __future__ import annotations

import shapely
from shapely.geometry import Point
from shapely.strtree import STRtree

from doomgen.construction.checks.base import Check
from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import Movement
from doomgen.construction.statements import PlacedThing
from doomgen.engine.limits import PLAYER_RADIUS
from doomgen.engine.things import ALL_SKILLS, PLAYER_STARTS, ThingType
from doomgen.shapes import rect


class StartCheck(Check):
    """Reports missing starts, and players with more than one."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        hint = "Add a PLAYER1_START thing."
        if not site.starts:
            site.problems.error("Map", "has no player start", hint)
        elif not any(thing.number == ThingType.PLAYER1_START for thing in site.things):
            message = "nobody can play it alone"
            site.problems.warn("Map", message, hint)
        seen: dict[int, PlacedThing] = {}
        for thing in site.things:
            if thing.number not in PLAYER_STARTS:
                continue
            first = seen.setdefault(thing.number, thing)
            if first is not thing and _appear_together(first, thing):
                hint = "Only a lifeless copy of the player appears at the first one."
                site.warn(thing.owner, f"the player already has {first.owner}", hint)


class KindCheck(Check):
    """Reports numbers that neither the engine nor the resources know."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        if site.engine.limits:
            return
        for thing in site.things:
            if not site.resources.things.has_number(thing.number):
                hint = "Give the resources DECORATE code with this number."
                site.warn(thing.owner, "no kind of thing has this number", hint)


class PositionCheck(Check):
    def run(self, site: FinishedSite, movement: Movement) -> None:
        for thing in site.things:
            report = site.error if thing.is_start else site.warn
            if site.plan.layout.area_at(thing.x, thing.y) is None:
                report(thing.owner, "is not in any area")
            elif thing.actor.is_solid:
                floor = movement.floor(thing.actor.radius)
                spot = Point(thing.x, thing.y)
                if floor.is_empty or floor.distance(spot) > 1:
                    report(thing.owner, "is stuck in a wall", "Move it further inside.")


class SizeCheck(Check):
    """Reports what is taller than its area ever gets."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        for thing in site.things:
            area = site.plan.layout.area_at(thing.x, thing.y)
            if area is None or not thing.actor.is_solid:
                continue
            space = max(
                level.ceiling - level.floor.lowest for level in movement.levels(area)
            )
            if thing.actor.height > space:
                report = site.error if thing.is_start else site.warn
                hint = f"It needs {thing.actor.height} units, there are {space}."
                report(thing.owner, "cannot move, the ceiling is too low", hint)


class ArrivalCheck(Check):
    """Reports what stands in the way of players who come from a teleporter."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        size = 2 * PLAYER_RADIUS
        landings = [
            (thing, rect(thing.x, thing.y, size, size))
            for thing in site.things
            if thing.number == ThingType.TELEPORT_LANDING
        ]
        for thing in site.things:
            if not thing.actor.is_solid or thing.actor.is_monster or thing.is_start:
                continue
            for landing, space in landings:
                if shapely.area(shapely.intersection(thing.polygon, space)):
                    hint = "Players get stuck in it."
                    site.warn(thing.owner, f"stands where {landing.owner} ends", hint)


class OverlapCheck(Check):
    def run(self, site: FinishedSite, movement: Movement) -> None:
        solid = [
            thing
            for thing in site.things
            if thing.actor.is_solid and thing.number != ThingType.DEATHMATCH_START
        ]
        spaces = STRtree([thing.polygon for thing in solid])
        touching = spaces.query(spaces.geometries, predicate="intersects")
        for number, other in sorted(touching.T.tolist()):
            first, second = solid[number], solid[other]
            if (
                number < other
                and shapely.area(shapely.intersection(first.polygon, second.polygon))
                and _appear_together(first, second)
                and _share_height(first, second)
            ):
                site.warn(second.owner, f"overlaps {first.owner}")


def _share_height(first: PlacedThing, second: PlacedThing) -> bool:
    """Whether neither thing is above the other."""
    return (
        first.height < second.height + second.actor.height
        and second.height < first.height + first.actor.height
    )


def _appear_together(first: PlacedThing, second: PlacedThing) -> bool:
    """Whether some skill level has both things."""
    return bool(first.flags & second.flags & ALL_SKILLS)

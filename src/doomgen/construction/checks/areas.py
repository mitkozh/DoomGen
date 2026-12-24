"""Checks on single areas."""

from __future__ import annotations

from doomgen.construction.checks.base import Check
from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import Movement
from doomgen.engine.limits import MAP_MAX_COORD, MAP_MIN_COORD


class SpaceCheck(Check):
    def run(self, site: FinishedSite, movement: Movement) -> None:
        for name, part in site.owners.items():
            if site.plan.region(name).is_empty:
                hint = "It is outside the bounds or fully covered."
                site.error(part, "has no space", hint)


class RangeCheck(Check):
    """Reports areas with corners that no map format can store."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        for name, part in site.owners.items():
            region = site.plan.region(name)
            if region.is_empty:
                continue
            left, bottom, right, top = region.bounds
            if min(left, bottom) < MAP_MIN_COORD or max(right, top) > MAP_MAX_COORD:
                hint = f"Keep it between {MAP_MIN_COORD} and {MAP_MAX_COORD}."
                site.error(part, "goes beyond the edge of the largest map", hint)


class HeightCheck(Check):
    def run(self, site: FinishedSite, movement: Movement) -> None:
        for name, part in site.owners.items():
            config = site.plan.config(name)
            if config.ceiling < config.floor:
                site.error(part, "the ceiling is below the floor")


class ReachabilityCheck(Check):
    def run(self, site: FinishedSite, movement: Movement) -> None:
        if not movement.starts:
            return
        for area in site.areas:
            if area.must_reach and area.name not in movement.reachable:
                site.warn(area.owner, "cannot be reached by a player")

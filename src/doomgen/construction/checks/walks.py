"""Checks on the ways from one area to another."""

from __future__ import annotations

from collections import defaultdict
from typing import NamedTuple

from shapely.ops import unary_union

from doomgen.construction.checks.base import Check
from doomgen.construction.conditions import Condition
from doomgen.construction.finished import FinishedSite
from doomgen.construction.motions import headroom, rise
from doomgen.construction.movement import Movement
from doomgen.engine.limits import MAX_STEP_HEIGHT, PLAYER_HEIGHT, PLAYER_RADIUS
from doomgen.problems import Owner
from doomgen.shapes import polygons


class StepCheck(Check):
    def run(self, site: FinishedSite, movement: Movement) -> None:
        for walk in movement.walks:
            highest = max(
                (
                    min(
                        rise(first, second)
                        for first in movement.levels(start)
                        for second in movement.levels(end)
                    )
                    for start, end in walk.pairs
                ),
                default=0,
            )
            if highest > MAX_STEP_HEIGHT:
                site.error(
                    walk.owner,
                    f"a step of {highest} units is too high to climb",
                    f"Players climb at most {MAX_STEP_HEIGHT}; add steps.",
                )


class HeadroomCheck(Check):
    def run(self, site: FinishedSite, movement: Movement) -> None:
        for walk in movement.walks:
            lowest = min(
                (
                    max(
                        headroom(first, second)
                        for first in movement.levels(start)
                        for second in movement.levels(end)
                    )
                    for start, end in walk.pairs
                ),
                default=PLAYER_HEIGHT,
            )
            if lowest < PLAYER_HEIGHT:
                site.error(
                    walk.owner,
                    "too low for a player",
                    f"Players need {PLAYER_HEIGHT} units, this leaves {lowest}.",
                )


class WidthCheck(Check):
    def run(self, site: FinishedSite, movement: Movement) -> None:
        for walk in movement.walks:
            regions = [site.plan.region(area) for area in walk.areas]
            floor = movement.floor(PLAYER_RADIUS).intersection(unary_union(regions))
            if not any(
                part.intersects(regions[0]) and part.intersects(regions[-1])
                for part in polygons(floor)
            ):
                site.error(
                    walk.owner,
                    "too narrow for a player",
                    f"Players are {2 * PLAYER_RADIUS} units wide.",
                )


class BlockedCheck(Check):
    """Reports what stays closed although players get next to it."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        if not movement.starts:
            return
        for area, part in movement.stuck.items():
            tag = site.plan.config(area).tag
            hint = f"Add a Switch with an action for the tag {tag}."
            site.warn(part, "nothing moves it", hint)
        gates = _find_gates(site, movement)
        for part, alternatives in gates.items():
            if any(movement.is_open(gate.needs) for gate in alternatives):
                continue
            first = alternatives[0]
            closed = [need for need in first.needs if not movement.is_open((need,))]
            if not closed:
                hint = "One player has to meet all of its conditions."
                site.warn(part, "different players can do only a part each", hint)
                continue
            condition = closed[0]
            findings = movement.findings_without(condition)
            if findings.areas.intersection(first.nearby):
                reason = condition.explain(findings)
                site.warn(part, reason.message, reason.hint)


class TrapCheck(Check):
    """Reports where players stay alive but have no way to an exit anymore."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        for area in site.areas:
            if area.name in movement.traps and not area.config.damage:
                hint = "Add steps, a lift or a teleporter."
                site.warn(area.owner, "players cannot get from here to an exit", hint)


class _Gate(NamedTuple):
    """Something that is only open under conditions, and the areas next to it."""

    nearby: tuple[str, ...]
    needs: tuple[Condition, ...]


def _find_gates(site: FinishedSite, movement: Movement) -> dict[Owner, list[_Gate]]:
    """The gates of every part, any of which is enough to pass."""
    gates = defaultdict(list)
    rooms = {area.name for area in site.areas}
    for motion in movement.motions:
        if motion.area not in rooms:
            gate = _Gate(movement.around(motion.area), motion.needs)
            gates[motion.owner].append(gate)
    for way in site.ways:
        if way.needs:
            gates[way.owner].append(_Gate((way.start,), way.needs))
    return gates

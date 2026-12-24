"""Checks on the actions of lines and things."""

from __future__ import annotations

import itertools
from collections.abc import Iterable

from doomgen.construction.areas import Tag
from doomgen.construction.checks.base import Check
from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import Movement
from doomgen.engine.actions import IdKind
from doomgen.problems import did_you_mean


class ExitCheck(Check):
    """Reports exits that nobody gets to."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        if not movement.starts:
            return
        for starter in movement.starters:
            if not starter.action.ends_map:
                continue
            if not movement.gets_to(starter):
                site.warn(starter.owner, "players cannot get there")
            elif not movement.is_open(starter.needs):
                site.warn(starter.owner, "players cannot find its key")


class TagCheck(Check):
    """Reports actions for tags and names that nothing on the map has."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        areas = {0, *(config.tag for config in site.plan.areas.values())}
        for part, action in site.actions:
            if action.tag not in areas:
                message = f"no area has the tag {action.tag} of its action"
                site.warn(part, message, _suggest(action.tag, areas))
        if not site.scripts.is_empty:  # Scripts can give names to things.
            return
        known = {
            (IdKind.LINE, "line"): {line.border.line_id for line in site.plan.borders},
            (IdKind.THING, "thing"): {thing.tid for thing in site.things},
            (IdKind.POLYOBJECT, "wall"): {block.name for block in site.polyobjects},
        }
        for (part, action), (kind, what) in itertools.product(site.actions, known):
            for name in {found for of, found in action.ids if of is kind}:
                if isinstance(name, str) and name not in known[kind, what]:
                    message = f"no {what} has the name {name} in its action"
                    site.warn(part, message, _suggest(name, known[kind, what]))


def _suggest(name: Tag, known: Iterable[Tag]) -> str:
    return did_you_mean(str(name), [tag for tag in known if isinstance(tag, str)])

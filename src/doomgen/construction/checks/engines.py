"""Checks on what the format and the engine of a map can store and use."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from contextlib import suppress

from doomgen.construction.checks.base import Check
from doomgen.construction.finished import FinishedSite
from doomgen.construction.formats import FORMATS, find_losses, write_action
from doomgen.construction.movement import Movement
from doomgen.engine import ACTIONS, FLAGS, Engine
from doomgen.engine.actions import Action
from doomgen.engine.limits import NUMBERED_MAP
from doomgen.engine.sectors import is_sector_type
from doomgen.engine.tables import GZDOOM_FIELDS, GZDOOM_THINGS, EngineLimits


class FormatCheck(Check):
    """Reports what the map format has no place for."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        hint = "Without a format, the map gets one that fits."
        if site.engine.limits:
            hint = f"It is the best format that {site.engine} reads."
        for owner, message in find_losses(site, site.format):
            site.problems.error(owner, message, hint)


class EngineCheck(Check):
    """Reports what only works in ZDoom if the map is for another engine."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        self._check_sector_types(site)
        limits = site.engine.limits
        if limits is None:
            return
        if site.format not in FORMATS[site.engine]:
            message = f"{site.engine} does not read {site.format.name} format"
            site.problems.error("Map", message)
        if site.resources.things.own or site.resources.textures:
            message = f"{site.engine} cannot add monsters or textures"
            site.problems.error("Resources", message)
        if not re.fullmatch(NUMBERED_MAP, site.name):
            message = f"{site.engine} only finds maps with names like MAP01 or E1M1"
            site.problems.error("Map", message)
        if site.info:
            message = f"{site.engine} has no title, music or sky for single maps"
            site.problems.error("Map", message)
        self._check_things(site, limits)
        self._check_lines(site, limits)

    @staticmethod
    def _check_sector_types(site: FinishedSite) -> None:
        limits = site.engine.limits
        is_known = limits.sector_types.__contains__ if limits else is_sector_type
        for name, part in site.owners.items():
            number = site.plan.config(name).type
            if not is_known(number):
                site.error(part, f"{site.engine} has no sector type {number}")

    @staticmethod
    def _check_things(site: FinishedSite, limits: EngineLimits) -> None:
        for thing in site.things:
            if thing.number not in limits.things:
                site.error(thing.owner, f"{site.engine} does not know it")
            with suppress(ValueError):
                unknown = site.format.thing_flags(thing.flags) & ~limits.thing_flags
                for name, bit in FLAGS.items():
                    if name.startswith("BTF_") and bit & unknown:
                        site.error(thing.owner, f"{site.engine} has no flag {name}")

    @staticmethod
    def _check_lines(site: FinishedSite, limits: EngineLimits) -> None:
        for owner, action, trigger in site.line_actions:
            with suppress(ValueError):
                line = write_action(site.format, site.number_action(action), trigger)
                if line.special not in limits.line_types:
                    site.error(owner, f"{site.engine} has no {action}")


class AdditionCheck(Check):
    """Reports what only GZDoom has if the map is for ViZDoom."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        if site.engine is not Engine.VIZDOOM:
            return
        for owner, additions in self._find_additions(site):
            for addition in additions:
                site.problems.error(owner, f"only GZDoom has {addition}")

    def _find_additions(
        self, site: FinishedSite
    ) -> Iterator[tuple[object, Iterable[str]]]:
        if site.resources.has_zscript:
            yield "Resources", ["ZScript"]
        for owner, action in site.actions:
            yield owner, self._new_in(action)
        for name, part in site.owners.items():
            config = site.plan.config(name)
            for block in ("sector", "sidedef", "linedef"):
                yield part, _new_fields(config.fields(block), block)
        for link in site.plan.borders:
            for block in ("sidedef", "linedef"):
                yield link.owner, _new_fields(link.border.extra, block)
        for thing in site.things:
            yield thing.owner, _new_fields(thing.extra, "thing")
            is_new = thing.number in GZDOOM_THINGS.difference(
                site.resources.things.own_numbers
            )
            yield thing.owner, [thing.actor.name] if is_new else []

    @staticmethod
    def _new_in(action: Action) -> Iterator[str]:
        kind = ACTIONS[action.name]
        if kind.zdoom_count is None:
            yield str(action)
        elif any(action.arguments[kind.zdoom_count :]):
            added = kind.parameters[kind.zdoom_count :]
            yield f"{' and '.join(added)} of {action.name}"


def _new_fields(fields: Iterable[str], block: str) -> list[str]:
    return sorted(name for name in fields if (block, name) in GZDOOM_FIELDS)

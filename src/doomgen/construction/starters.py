"""Where on a map its actions start."""

from __future__ import annotations

from typing import NamedTuple

from shapely.geometry import Point
from shapely.geometry.base import BaseGeometry

from doomgen.construction.conditions import Condition, HasKey
from doomgen.construction.state import SiteState
from doomgen.engine import LOCKS
from doomgen.engine.actions import Action
from doomgen.problems import Owner


class Starter(NamedTuple):
    """An action that players can start in an area."""

    owner: Owner
    area: str
    action: Action
    where: BaseGeometry
    beyond: str | None = None
    """The area behind the line, which an action without a tag affects."""
    repeats: bool = True

    @property
    def needs(self) -> tuple[Condition, ...]:
        lock = self.action.lock
        return (HasKey(lock),) if lock in LOCKS else ()


def find_starters(site: SiteState) -> list[Starter]:
    """Every action of a line or thing."""
    lines = [
        Starter(
            link.owner,
            link.start,
            link.border.action,
            site.plan.border(link.start, link.end),
            link.end,
            link.border.trigger.repeats,
        )
        for link in site.plan.connections.values()
        if link.border.action
    ]
    walls = [
        Starter(
            panel.owner,
            panel.area,
            panel.border.action,
            panel.line,
            repeats=panel.border.trigger.repeats,
        )
        for panel in site.plan.panels
        if panel.border.action
    ]
    things = [
        Starter(thing.owner, area, thing.action, Point(thing.x, thing.y))
        for thing in site.things
        if thing.action and (area := site.plan.layout.area_at(thing.x, thing.y))
    ]
    return lines + walls + things

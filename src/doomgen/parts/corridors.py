"""Ways between areas that do not touch."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace

from doomgen.construction.areas import AreaConfig, Style
from doomgen.construction.borders import Border
from doomgen.construction.motions import Heights, Moves
from doomgen.construction.site import Site
from doomgen.defaults import STAIRWELL_TEXTURE, STEP_TEXTURE
from doomgen.engine.actions import AT_LOAD, Action
from doomgen.engine.limits import MAX_STEP_HEIGHT, STEEPEST_SLOPE, Count
from doomgen.geometry.ramps import RampPieces, cut_ramp
from doomgen.geometry.routing import CorridorRoute
from doomgen.geometry.stairs import StairCutter, step_heights
from doomgen.parts.base import Part
from doomgen.parts.doorways import Lift
from doomgen.parts.passages import Connector, Opening, Passage, WidePassage


@dataclass(frozen=True)
class Corridor(Connector):
    """Joins two separate areas with a level passage."""

    def join(self, site: Site) -> None:
        route = _find_route(self, site)
        if route is None:
            return
        start, end = site.plan.config(self.start), site.plan.config(self.end)
        ceiling = max(start.ceiling, end.ceiling)
        config = self.config(start.floor, ceiling)
        if site.claim(self, self.name, route.polygon, config):
            site.link(self, self.start, self.name, self.end)


@dataclass(frozen=True)
class Stairs(WidePassage):
    """Joins two separate areas with a stepped passage.

    It gets as many of the `steps` as there is room for.
    """

    steps: Count = 4
    style: Style = Style(
        floor_texture=STEP_TEXTURE,
        wall_texture=STAIRWELL_TEXTURE,
        lower_texture=STEP_TEXTURE,
        upper_texture=STEP_TEXTURE,
    )

    def variants(self) -> Sequence[Sequence[Part]]:
        """Also a corridor with a lift at its end, which takes less space."""
        return [*super().variants(), _with_lift(self)]

    def join(self, site: Site) -> None:
        route = _find_route(self, site)
        if route is None:
            return
        start, end = site.plan.config(self.start), site.plan.config(self.end)
        regions = StairCutter(site.plan.layout, route, self.start, self.end).cut_most(
            self.steps, preferred=_count_steps(start, end)
        )
        if regions is None:
            site.error(self, "no room for steps", "Move the areas apart.")
            return
        count = len(regions)
        if count < self.steps:
            site.warn(self, f"only {count} of {self.steps} steps fit")

        floors = step_heights(start.floor, end.floor, count)
        ceiling = max(start.ceiling, end.ceiling)
        names = [f"{self.name}/{number}" for number in range(1, count + 1)]
        for name, region, floor in zip(names, regions, floors, strict=True):
            if not site.claim(
                self, name, region, AreaConfig(floor, ceiling, self.style)
            ):
                return
        site.link(self, self.start, *names, self.end, two_way=True)


@dataclass(frozen=True)
class Ramp(WidePassage):
    """Joins two separate areas at different heights with a slope.

    There is a level landing at both ends, called `/start` and `/end`.
    """

    style: Style = Style(wall_texture=STAIRWELL_TEXTURE)

    def join(self, site: Site) -> None:
        start, end = site.plan.config(self.start), site.plan.config(self.end)
        if start.floor == end.floor:
            site.error(self, "both floors are at the same height", "Use a Corridor.")
        elif route := _find_route(self, site):
            regions = site.plan.region(self.start), site.plan.region(self.end)
            pieces = cut_ramp(route, *regions)
            rise = abs(end.floor - start.floor)
            if pieces is None or rise >= STEEPEST_SLOPE * pieces.length:
                hint = "Move the areas apart, or use Stairs or a Lift."
                site.error(self, "no room for a slope that players can climb", hint)
            else:
                self._build(site, pieces, start, end)

    def _build(
        self, site: Site, pieces: RampPieces, start: AreaConfig, end: AreaConfig
    ) -> None:
        ceiling = max(start.ceiling, end.ceiling)
        low, high = sorted((start.floor, end.floor))
        names = f"{self.name}/start", self.name, f"{self.name}/end"
        floors = start.floor, low, end.floor
        regions = pieces.first, pieces.slope, pieces.last
        for name, region, floor in zip(names, regions, floors, strict=True):
            config = AreaConfig(floor, ceiling, self.style)
            if not site.claim(self, name, region, config):
                return
        top = names[0] if start.floor == high else names[2]
        site.connect(self, self.name, top, Border(Action("Plane_Align"), AT_LOAD))
        site.move(self, self.name, Moves(Heights(low, high)))
        site.link(self, self.start, *names, self.end, two_way=True)


@dataclass(frozen=True)
class AutoPassage(WidePassage):
    """Joins two areas in the simplest way that players can walk.

    Areas that touch get an opening or a lift, and others a corridor or stairs.
    """

    style: Style = Style()
    """That of a corridor."""

    def variants(self) -> Sequence[Sequence[Part]]:
        """Also a corridor with a lift at its end, which takes less space."""
        return [*super().variants(), _with_lift(self)]

    def door_ends(self, is_level: bool) -> tuple[str, str]:
        """The two areas to put a door between.

        In a corridor, the door is at the end. With stairs, it is before the first step.
        """
        return (self.name, self.end) if is_level else (self.start, f"{self.name}/1")

    def join(self, site: Site) -> None:
        start, end = site.plan.config(self.start), site.plan.config(self.end)
        is_level = abs(start.floor - end.floor) <= MAX_STEP_HEIGHT
        ends = self.start, self.end
        passage: Passage
        if site.plan.layout.are_touching(*ends):
            passage = Opening(*ends) if is_level else Lift(*ends, self.width)
        elif is_level:
            passage = Corridor(*ends, self.width, self.style)
        else:
            passage = Stairs(*ends, self.width, _count_steps(start, end))
        replace(passage, name=self.name).join(site)


def _with_lift(passage: WidePassage) -> Sequence[Part]:
    """A corridor and a lift in place of another passage."""
    corridor = Corridor(passage.start, passage.end, passage.width, name=passage.name)
    return corridor, Lift(passage.name, passage.end, passage.width)


def _count_steps(start: AreaConfig, end: AreaConfig) -> int:
    """The fewest steps on which players can climb between two floors."""
    return math.ceil(abs(end.floor - start.floor) / MAX_STEP_HEIGHT) - 1


def _find_route(passage: Corridor | Stairs | Ramp, site: Site) -> CorridorRoute | None:
    route = site.route(passage.start, passage.end, passage.width)
    if route is None:
        site.error(passage, "no way through", "Clear the space between the areas.")
    return route

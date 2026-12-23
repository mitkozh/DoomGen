"""What parts ask for while a map is built, such as areas, walks and things."""

from __future__ import annotations

import itertools
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import Any, TypedDict

from shapely.geometry import Polygon

from doomgen.construction.areas import AreaConfig, Tag
from doomgen.construction.conditions import Condition
from doomgen.construction.motions import Motion
from doomgen.engine.actions import Action
from doomgen.engine.decorate import Actor
from doomgen.engine.things import ALL_SKILLS, PLAYER_STARTS, ThingType
from doomgen.geometry.arrangement import AreaMode
from doomgen.geometry.styles import GeometryStyle
from doomgen.problems import Owner
from doomgen.shapes import Region, rect

STARTS = frozenset({*PLAYER_STARTS, ThingType.DEATHMATCH_START})


@dataclass(frozen=True)
class Reservation:
    """An area as it was asked for, before its walls are fitted."""

    owner: Owner
    name: str
    outline: Region
    config: AreaConfig
    geometry: GeometryStyle
    mode: AreaMode
    must_reach: bool


@dataclass(frozen=True)
class Walk:
    """A walk from one area to another that has to be possible."""

    owner: Owner
    areas: tuple[str, ...]
    two_way: bool

    @property
    def pairs(self) -> list[tuple[str, str]]:
        """Every step of the walk, also those back if it goes both ways."""
        there = list(itertools.pairwise(self.areas))
        return there + [(end, start) for start, end in there if self.two_way]

    def via(self, start: str, space: str, end: str) -> Walk:
        """The same walk with `space` between `start` and `end`."""
        areas = [self.areas[0]]
        for pair in itertools.pairwise(self.areas):
            areas += [space, pair[1]] if {*pair} == {start, end} else [pair[1]]
        return replace(self, areas=tuple(areas))


@dataclass(frozen=True)
class Way:
    """How players get from one area to another, unless it is too high or too low."""

    owner: Owner
    start: str
    end: str
    needs: tuple[Condition, ...] = ()
    ignores_height: bool = False

    def moved(self, area: str, other: str) -> Way:
        """The same way with `other` in place of `area`."""
        start, end = (
            other if name == area else name for name in (self.start, self.end)
        )
        return replace(self, start=start, end=end)


@dataclass(frozen=True)
class AreaMotion:
    """How an area moves once all its needs are met."""

    owner: Owner
    area: str
    how: Motion
    needs: tuple[Condition, ...] = ()


class ThingOptions(TypedDict, total=False):
    """The settings of a `PlacedThing` besides its kind and place."""

    angle: int
    flags: int
    tid: Tag
    height: int
    action: Action | None
    args: Sequence[Tag]
    extra: Mapping[str, Any]


@dataclass(frozen=True)
class PlacedThing:
    owner: Owner
    number: int
    actor: Actor
    x: float
    y: float
    angle: int = 0
    flags: int = ALL_SKILLS
    tid: Tag = 0
    height: int = 0
    action: Action | None = None
    args: Sequence[Tag] = ()
    """Names among them stand for the ids of other things."""
    extra: Mapping[str, Any] = field(default_factory=dict)
    """Fields that only text maps have."""
    tid_offset: int = 0
    """Its place in a row of things that have a `tid` together."""

    @property
    def has_action_fields(self) -> bool:
        """Whether it has anything that Doom format has no place for."""
        return bool(self.tid or self.height or self.action or any(self.args))

    @property
    def is_start(self) -> bool:
        """Whether players enter the map here."""
        return self.number in STARTS

    @property
    def helps_players(self) -> bool:
        """Whether it can change where players get to."""
        is_key = self.actor.item == "Key"
        return bool(self.is_start or is_key or self.action or self.tid)

    @cached_property
    def polygon(self) -> Polygon:
        """The square that it occupies."""
        size = 2 * self.actor.radius
        return rect(self.x, self.y, size, size)

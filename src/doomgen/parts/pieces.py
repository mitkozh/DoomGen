"""Pieces of areas that do something of their own."""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Annotated, TypeAlias

from shapely.geometry import MultiPolygon, Polygon

from doomgen.construction.areas import Angle, AreaConfig, Name, Style, Tag
from doomgen.construction.borders import Border
from doomgen.construction.closets import Starter
from doomgen.construction.motions import Heights, Moves
from doomgen.construction.site import Site
from doomgen.construction.slabs import Slab, Surface
from doomgen.defaults import WATER_OPACITY, WATER_TEXTURE
from doomgen.engine.actions import Action, Activation, Trigger
from doomgen.engine.limits import MAX_LINE_LENGTH, Height, Opacity
from doomgen.engine.specials import SlabKind
from doomgen.engine.tables import ARGUMENTS, LIMITS
from doomgen.parts.base import Named
from doomgen.parts.inlays import find_piece, settle
from doomgen.storage import Between

_LENGTH_PER_SPEED = 2 ** LIMITS["SCROLL_SHIFT"]
"""Length of the line that makes a conveyor move a unit per tic."""
_SCROLL_AND_CARRY = ARGUMENTS["SCROLL_ONLY_THINGS"] + 1
"""Everything above the number for things alone moves the texture as well."""

Speed: TypeAlias = Annotated[
    float, Between(1 / _LENGTH_PER_SPEED, MAX_LINE_LENGTH / _LENGTH_PER_SPEED)
]
"""What a line can set with its length, which is at least one unit."""


@dataclass(frozen=True)
class Crusher(Named):
    """A ceiling that comes down on whoever walks under it, again and again.

    Another `action` makes it faster or lets a switch start it by its tag.
    """

    area: Name
    outline: Polygon | MultiPolygon
    style: Style | None = None
    """That of the area by default."""
    action: Action = field(default=Action("Ceiling_CrushAndRaiseDist"), kw_only=True)
    trigger: Trigger = field(default=Trigger(Activation.WALK), kw_only=True)

    @property
    def default_name(self) -> str:
        return f"{self.area}-crusher"

    def split(self, site: Site) -> None:
        if region := find_piece(self, site, self.area, self.outline):
            config = site.plan.config(self.area)
            config = replace(config, style=self.style or config.style)
            border = Border(self.action, self.trigger)
            site.inlay(self, self.name, self.area, region, config, border)


@dataclass(frozen=True)
class Conveyor(Named):
    """A floor that carries players and things along."""

    area: Name
    angle: Angle
    speed: Speed = 2
    """Units per tic; a second has 35."""
    outline: Polygon | MultiPolygon | None = None
    """The whole area by default."""
    style: Style | None = None
    """That of the area by default."""

    @property
    def default_name(self) -> str:
        return f"{self.area}-conveyor"

    def split(self, site: Site) -> None:
        if not site.has_space(self, self.area):
            return
        config = site.plan.config(self.area)
        tag = _own_tag(self, config)
        config = replace(config, style=self.style or config.style, tag=tag)
        if settle(self, site, self.area, self.outline, config):
            turn = math.radians(self.angle)
            length = self.speed * _LENGTH_PER_SPEED
            direction = length * math.cos(turn), length * math.sin(turn)
            site.closets.append(Starter(self, _scroll(tag), direction))


@dataclass(frozen=True)
class Water(Named):
    """Fills an area up to its `surface`, so that players swim in it.

    In Boom, they walk on the ground below it.
    """

    area: Name
    surface: Height
    outline: Polygon | MultiPolygon | None = None
    """The whole area by default."""
    texture: str = WATER_TEXTURE
    opacity: Opacity = WATER_OPACITY

    @property
    def default_name(self) -> str:
        return f"{self.area}-water"

    def split(self, site: Site) -> None:
        if not site.has_space(self, self.area):
            return
        config = site.plan.config(self.area)
        if not config.floor < self.surface <= config.ceiling:
            hint = f"The area is open from {config.floor} to {config.ceiling}."
            site.error(self, "the surface is not between floor and ceiling", hint)
            return
        config = replace(config, tag=_own_tag(self, config))
        name = settle(self, site, self.area, self.outline, config)
        if name:
            self._fill(site, name, config)

    def _fill(self, site: Site, area: str, config: AreaConfig) -> None:
        if not site.engine.is_zdoom:
            surface = Surface(self, area, config.tag, self.surface, self.texture)
            site.closets.append(surface)
            return
        style = Style(self.texture, self.texture, self.texture)
        heights = config.floor, self.surface
        site.closets.append(
            Slab(
                self,
                area,
                config.tag,
                *heights,
                style,
                SlabKind.LIQUID,
                self.opacity,
            )
        )
        site.move(self, area, Moves(Heights(*heights)))


def _scroll(tag: Tag) -> Action:
    """Moves everything on a floor in the direction of the line with the action."""
    # The table names the arguments after the version for scripts. On a line, they
    # say what sets the speed and what moves.
    return Action(
        "Scroll_Floor",
        tag=tag,
        x_move=ARGUMENTS["SCROLL_LIKE_LINE"],
        y_move=_SCROLL_AND_CARRY,
    )


def _own_tag(part: Conveyor | Water, config: AreaConfig) -> Tag:
    """Its name, unless it is for a whole area that has a tag."""
    return part.name if part.outline or not config.tag else config.tag

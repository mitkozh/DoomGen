"""Ways between areas."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from doomgen.construction.areas import (
    AreaConfig,
    AreaFields,
    LineFields,
    Name,
    Names,
    Style,
    Tag,
)
from doomgen.construction.borders import Border, WindowBorder
from doomgen.construction.site import Site
from doomgen.defaults import GRATE_TEXTURE, PASSAGE_WIDTH
from doomgen.engine.actions import Action, Activation, Trigger
from doomgen.engine.limits import MAP_MAX_COORD, PLAYER_RADIUS, Height, Length, Number
from doomgen.engine.specials import LinedefFlags
from doomgen.geometry.free_space import free_space
from doomgen.parts.base import Named, Part
from doomgen.shapes import Region


def check_size(part: Part, site: Site, place: Region) -> None:
    """Report a lift or a shaft in which players do not fit."""
    if free_space(place, PLAYER_RADIUS).is_empty:
        hint = f"Players are {2 * PLAYER_RADIUS} units wide."
        site.error(part, "too small for a player", hint)


@dataclass(frozen=True)
class Passage(Named):
    """Joins two areas; its name is that of the space in between."""

    start: Name
    end: Name

    def connect(self, site: Site) -> None:
        if self.start == self.end:
            site.error(self, "an area cannot be joined to itself")
        elif site.has_space(self, *sorted((self.start, self.end))):
            self.join(site)

    @abstractmethod
    def join(self, site: Site) -> None:
        """Link `start` to `end`, which both have space."""

    @property
    def default_name(self) -> str:
        return f"{self.start}-{self.end}"

    def alternatives(self) -> Sequence[Sequence[Part]]:
        """Other passages to try, and last of all no passage."""
        return [*self.variants(), ()]

    def variants(self) -> Sequence[Sequence[Part]]:
        """Other passages between the same areas."""
        return ()


@dataclass(frozen=True)
class WidePassage(Passage):
    """A passage that can be wide or narrow."""

    width: Length = PASSAGE_WIDTH

    def variants(self) -> Sequence[Sequence[Part]]:
        widths = min(self.width * 3 // 2, MAP_MAX_COORD), max(self.width * 3 // 4, 1)
        return [
            (replace(self, width=width),) for width in widths if width != self.width
        ]


@dataclass(frozen=True)
class Opening(Passage):
    """Removes the wall between two touching areas."""

    action: Action | None = field(default=None, kw_only=True)
    """What players start from the side of `start`."""
    trigger: Trigger = field(default=Trigger(Activation.WALK), kw_only=True)
    line_id: Tag = field(default=0, kw_only=True)
    """By which scripts and other lines find the lines in between."""
    flags: LinedefFlags = field(default=LinedefFlags.NONE, kw_only=True)
    """Such as `LinedefFlags.BLOCK_SOUND | LinedefFlags.NOT_ON_MAP`."""
    extra: LineFields = field(default_factory=dict, kw_only=True)
    """Fields of text maps (UDMF) for the lines in between."""

    @property
    def default_name(self) -> str:
        return f"{super().default_name} opening"

    def join(self, site: Site) -> None:
        if site.plan.border(self.start, self.end).is_empty:
            site.error(self, "the areas do not touch", "Use a Corridor or Stairs.")
        else:
            border = Border(
                self.action,
                self.trigger,
                self.line_id,
                self.extra,
                self.flags,
            )
            site.link(self, self.start, self.end, border=border)


@dataclass(frozen=True)
class Grate(Passage):
    """Hangs a texture between two touching areas, such as bars to look through.

    With `is_blocking=False`, it is a wall that players can walk through.
    """

    texture: str = GRATE_TEXTURE
    is_blocking: bool = True

    @property
    def default_name(self) -> str:
        return f"{super().default_name} grate"

    def join(self, site: Site) -> None:
        if site.plan.border(self.start, self.end).is_empty:
            site.error(self, "the areas do not touch")
            return
        border = WindowBorder(texture=self.texture, is_blocking=self.is_blocking)
        site.connect(self, self.start, self.end, border)
        if not self.is_blocking:
            site.expect_walk(self, self.start, self.end)


@dataclass(frozen=True)
class Openings(Part):
    """Removes the walls between all touching areas that no other passage joins.

    With `areas`, only those among them.
    """

    areas: Names = ()

    def connect(self, site: Site) -> None:
        areas = site.find_areas(self, self.areas)
        if areas or not self.areas:
            site.open_rest(self, areas)


@dataclass(frozen=True)
class Connector(WidePassage):
    """Joins two areas with a space of its own.

    The heights follow from the areas unless they are given.
    """

    style: Style = Style()
    floor: Height | None = field(default=None, kw_only=True)
    ceiling: Height | None = field(default=None, kw_only=True)
    special: Number = field(default=0, kw_only=True)
    tag: Tag = field(default=0, kw_only=True)
    extra: AreaFields = field(default_factory=dict, kw_only=True)
    """Fields of text maps (UDMF) for the space or the lines around it."""

    def config(self, floor: int, ceiling: int) -> AreaConfig:
        """Settings of the space, with these heights by default."""
        return AreaConfig(
            floor if self.floor is None else self.floor,
            ceiling if self.ceiling is None else self.ceiling,
            self.style,
            self.special,
            self.tag,
            extra=self.extra,
        )

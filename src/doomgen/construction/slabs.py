"""Floors above floors and liquids, which areas get from a closet.

The engine copies the heights and textures of the closet to all areas with a tag.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from doomgen.construction.areas import Style, Tag
from doomgen.construction.closets import Closet, add_starter
from doomgen.engine.actions import AT_LOAD, Action, Trigger
from doomgen.engine.specials import SlabKind
from doomgen.wad.mapdata import DoomMapData

if TYPE_CHECKING:
    from doomgen.construction.finished import FinishedSite


@dataclass(frozen=True)
class Slab(Closet):
    """A floor or a liquid above the floor of an area, between two heights."""

    area: str
    tag: Tag
    bottom: int
    top: int
    style: Style
    kind: SlabKind = SlabKind.SOLID
    opacity: int = 255

    @property
    def is_solid(self) -> bool:
        return self.kind is SlabKind.SOLID

    @property
    def action(self) -> Action:
        """What gives it to the area."""
        return Action(
            "Sector_Set3DFloor", tag=self.tag, arg1=self.kind, arg3=self.opacity
        )

    @property
    def line_actions(self) -> Sequence[tuple[Action, Trigger]]:
        return ((self.action, AT_LOAD),)

    @property
    def flats(self) -> Collection[str]:
        return self.style.flats

    @property
    def wall_textures(self) -> Collection[str]:
        return self.style.wall_textures

    def write(
        self, data: DoomMapData, site: FinishedSite, sectors: Mapping[str, int]
    ) -> None:
        sector = data.add_sector(
            self.bottom,
            self.top,
            floor_texture=self.style.ceiling_texture,
            ceiling_texture=self.style.floor_texture,
            light_level=site.plan.config(self.area).style.light_level,
        )
        action = site.number_action(self.action)
        add_starter(data, sector, action, texture=self.style.wall_texture)


@dataclass(frozen=True)
class Surface(Closet):
    """A floor that players sink through, for engines without liquids."""

    area: str
    tag: Tag
    height: int
    texture: str

    @property
    def action(self) -> Action:
        """What gives it to the area."""
        return Action("Transfer_Heights", tag=self.tag)

    @property
    def line_actions(self) -> Sequence[tuple[Action, Trigger]]:
        return ((self.action, AT_LOAD),)

    @property
    def flats(self) -> Collection[str]:
        return (self.texture,)

    def write(
        self, data: DoomMapData, site: FinishedSite, sectors: Mapping[str, int]
    ) -> None:
        config = site.plan.config(self.area)
        sector = data.add_sector(
            self.height,
            config.ceiling,
            floor_texture=self.texture,
            ceiling_texture=config.style.ceiling_texture,
            light_level=config.style.light_level,
        )
        add_starter(data, sector, site.number_action(self.action))

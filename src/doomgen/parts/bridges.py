"""Floors above floors."""

from __future__ import annotations

from dataclasses import dataclass, replace

from shapely.geometry import MultiPolygon, Polygon

from doomgen.construction.areas import Name, Style
from doomgen.construction.site import Site
from doomgen.construction.slabs import Slab
from doomgen.defaults import BRIDGE_FLOOR_TEXTURE, BRIDGE_TEXTURE, BRIDGE_THICKNESS
from doomgen.engine.limits import Height, Length, Opacity
from doomgen.parts.base import Named
from doomgen.parts.inlays import find_piece


@dataclass(frozen=True)
class Bridge(Named):
    """A solid floor in an area on which players walk while others pass below.

    Scripts move the floor below it by the tag of its name.
    """

    area: Name
    outline: Polygon | MultiPolygon
    floor: Height
    """Height of its upper side."""
    thickness: Length = BRIDGE_THICKNESS
    opacity: Opacity = 255
    """Lower for glass; 0 cannot be seen at all."""
    style: Style = Style(
        floor_texture=BRIDGE_FLOOR_TEXTURE,
        ceiling_texture=BRIDGE_FLOOR_TEXTURE,
        wall_texture=BRIDGE_TEXTURE,
    )

    @property
    def default_name(self) -> str:
        return f"{self.area}-bridge"

    def split(self, site: Site) -> None:
        region = find_piece(self, site, self.area, self.outline)
        if region is None:
            return
        config = site.plan.config(self.area)
        bottom = self.floor - self.thickness
        if bottom < config.floor or self.floor > config.ceiling:
            hint = f"The area is open from {config.floor} to {config.ceiling}."
            site.error(self, "does not fit between floor and ceiling", hint)
        elif site.inlay(
            self, self.name, self.area, region, replace(config, tag=self.name)
        ):
            site.closets.append(
                Slab(
                    self,
                    self.name,
                    tag=self.name,
                    bottom=bottom,
                    top=self.floor,
                    style=self.style,
                    opacity=self.opacity,
                )
            )

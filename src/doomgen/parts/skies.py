"""What players see above and beyond a map."""

from __future__ import annotations

from dataclasses import dataclass

from doomgen.construction.areas import Name, Names, Point
from doomgen.construction.site import Site
from doomgen.engine.limits import PLAYER_HEIGHT, Height
from doomgen.parts.base import Part


@dataclass(frozen=True)
class Skybox(Part):
    """Shows an area as the sky of others, as if it were large and far away.

    Areas have a sky if the texture of their ceiling is `F_SKY1`.
    """

    room: Name
    """The area to show, which players do not have to reach."""
    areas: Names = ()
    """Where it is the sky; everywhere by default."""
    at: Point | None = None
    """From where players see the room; its middle by default."""
    height: Height = round(PLAYER_HEIGHT)

    def populate(self, site: Site) -> None:
        areas = site.find_areas(self, self.areas)
        if not site.has_space(self, self.room) or (self.areas and not areas):
            return
        at = self.at or site.plan.region(self.room).representative_point().coords[0]
        name = f"{self.room}-sky" if areas else 0
        site.place(self, "SkyViewpoint", *at, tid=name, height=self.height)
        for area in areas:
            spot = site.plan.region(area).representative_point()
            site.place(self, "SkyPicker", spot.x, spot.y, args=(name,))

    def __str__(self) -> str:
        return f"Skybox {self.room}"

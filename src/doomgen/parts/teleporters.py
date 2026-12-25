"""Teleporters between areas."""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

from shapely.geometry import Polygon

from doomgen.construction.areas import Point
from doomgen.construction.borders import Border
from doomgen.construction.site import Site
from doomgen.defaults import FIXTURE_SIZE, LANDING_TEXTURE, TELEPORTER_TEXTURE
from doomgen.engine.actions import Action, Activation, Trigger
from doomgen.engine.limits import Length
from doomgen.engine.things import ThingType
from doomgen.parts.fixtures import find_square, mark_floor
from doomgen.parts.passages import Passage


@dataclass(frozen=True)
class Teleporter(Passage):
    """Joins two areas, wherever they are, with a spot in each to step on.

    The seed picks the spots that are not given.
    """

    start_at: Point | None = None
    end_at: Point | None = None
    size: Length = FIXTURE_SIZE
    one_way: bool = field(default=False, kw_only=True)
    is_silent: bool = field(default=False, kw_only=True)
    """Whether players keep looking the same way, without fog and sound."""
    trigger: Trigger = field(
        default=Trigger(Activation.WALK, repeats=True, for_monsters=True), kw_only=True
    )
    texture: str = field(default=TELEPORTER_TEXTURE, kw_only=True)
    landing_texture: str = field(default=LANDING_TEXTURE, kw_only=True)
    """Marks the end of a teleporter that does not lead back."""

    @property
    def spots(self) -> tuple[str, str]:
        """Names of the two spots."""
        return f"{self.name}/start", f"{self.name}/end"

    def join(self, site: Site) -> None:
        start, end = self.spots
        squares = [
            find_square(self, site, self.start, start, self.start_at, self.size),
            find_square(self, site, self.end, end, self.end_at, self.size),
        ]
        if squares[0] and squares[1]:
            self._add_spot(site, self.start, start, squares[0], end)
            back = None if self.one_way else start
            self._add_spot(site, self.end, end, squares[1], back)

    def _add_spot(
        self, site: Site, area: str, name: str, square: Polygon, target: str | None
    ) -> None:
        """Add a spot that faces the middle of its area and leads to a `target`."""
        texture = self.texture if target else self.landing_texture
        config = replace(mark_floor(site.plan.config(area), texture), tag=name)
        kind = "Teleport_NoFog" if self.is_silent else "Teleport"
        action = Action(kind, sectortag=target) if target else None
        border = Border(action, self.trigger) if action else None
        spot, middle = square.centroid, site.plan.region(area).centroid
        angle = math.degrees(math.atan2(middle.y - spot.y, middle.x - spot.x))
        if site.inlay(self, name, area, square, config, border):
            landing = ThingType.TELEPORT_LANDING
            site.place(self, landing, spot.x, spot.y, angle=round(angle) % 360)
            if target:
                site.add_way(self, name, target)

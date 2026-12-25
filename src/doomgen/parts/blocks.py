"""Solid blocks that move sideways or turn, which the engine calls polyobjects."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Annotated

from shapely.geometry import LineString, Polygon

from doomgen.construction.areas import NewName, Style
from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import Movement
from doomgen.construction.polyobjects import Polyobject
from doomgen.construction.site import Site
from doomgen.defaults import DOOR_TEXTURE
from doomgen.engine.actions import Action
from doomgen.engine.limits import ANGLES_IN_CIRCLE, Count
from doomgen.parts.base import Part
from doomgen.parts.doorways import Doorway
from doomgen.shapes import XY, snap
from doomgen.storage import Between


class WhenBlocked(StrEnum):
    """What a block does to players in its way, by the names of its markers."""

    STOP = "PolySpawn"
    CRUSH = "PolySpawnCrush"
    HURT = "PolySpawnHurt"


@dataclass(frozen=True)
class MovingWall(Part):
    """A block in an area that actions such as `Polyobj_Move` move by its name.

    Scripts can use the name as well, for example `POLY_GATE`. The checks
    count it as a wall unless something moves it.
    """

    name: NewName
    outline: Polygon
    texture: str = DOOR_TEXTURE
    when_blocked: WhenBlocked = WhenBlocked.STOP

    def shape(self, site: Site) -> None:
        outline = snap(self.outline)
        middle = outline.centroid
        pivot = round(middle.x), round(middle.y)
        site.closets.append(
            Polyobject(self, self.name, outline, pivot, self.texture, self.when_blocked)
        )

    def check(self, site: FinishedSite, movement: Movement) -> None:
        middle = self.outline.representative_point()
        if site.plan.layout.area_at(middle.x, middle.y) is None:
            site.error(self, "is not in any area")

    def __str__(self) -> str:
        return f"MovingWall {self.name}"


@dataclass(frozen=True)
class SwingingDoor(Doorway):
    """Puts a door with a hinge between two touching areas, which opens by hand."""

    style: Style = Style()
    texture: str = field(default=DOOR_TEXTURE, kw_only=True)
    speed: Count = field(default=16, kw_only=True)
    angle: Annotated[float, Between(1, 359)] = field(default=90, kw_only=True)
    """How far it turns to the left, in degrees."""
    delay: Count = field(default=105, kw_only=True)
    """Tics until it closes; a second has 35."""

    def open(self, site: Site) -> None:
        super().open(site)
        leaf, hinge = _find_hinge(site.plan.region(self.name).minimum_rotated_rectangle)
        action = Action(
            "Polyobj_DoorSwing",
            po=self.name,
            speed=self.speed,
            angle=round(self.angle * ANGLES_IN_CIRCLE / 360),
            delay=self.delay,
        )
        site.closets.append(
            Polyobject(
                self, self.name, leaf, hinge, self.texture, WhenBlocked.STOP, action
            )
        )


def _find_hinge(frame: Polygon) -> tuple[Polygon, XY]:
    """The outline of a door that starts at its hinge, and the hinge."""
    corners = [(round(x), round(y)) for x, y in frame.exterior.coords[:-1]]
    first = min(
        range(4), key=lambda side: LineString([corners[side], corners[side - 3]]).length
    )
    corners = corners[first:] + corners[:first]
    (x1, y1), (x2, y2) = corners[:2]
    return Polygon(corners), (round((x1 + x2) / 2), round((y1 + y2) / 2))

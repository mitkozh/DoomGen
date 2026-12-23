"""Shafts between the storeys of a map, through which GZDoom sees and moves.

All storeys lie beside each other on the plan. A portal in a ceiling and one in a
floor join two of them, as if one was above the other.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import IntEnum
from typing import TYPE_CHECKING

from shapely.affinity import translate

from doomgen.construction.closets import CLOSET_MARGIN, Closet, add_loop, next_closet
from doomgen.engine.actions import AT_LOAD, Action, Trigger
from doomgen.shapes import XY, rect
from doomgen.wad.mapdata import DoomMapData

if TYPE_CHECKING:
    from doomgen.construction.finished import FinishedSite

_WALKABLE = 6
"""The kind of `Sector_SetPortal` that things get through."""


class Plane(IntEnum):
    """What a portal replaces, as `Sector_SetPortal` counts them."""

    FLOOR = 0
    CEILING = 1


class Mark(IntEnum):
    """The two lines of a portal; their distance is that of its two sides."""

    ANCHOR = 0
    REFERENCE = 1


@dataclass(frozen=True)
class Portal(Closet):
    """Joins the ceiling of one area to the floor of another.

    The tags of both are their names.
    """

    lower: str
    upper: str
    shift: XY
    """From the lower area to the upper one on the plan."""

    @property
    def line_actions(self) -> Sequence[tuple[Action, Trigger]]:
        return [
            (self._action(plane, mark), AT_LOAD) for plane in Plane for mark in Mark
        ]

    def write(
        self, data: DoomMapData, site: FinishedSite, sectors: Mapping[str, int]
    ) -> None:
        """Add a room that belongs to each area, as far apart as the areas are.

        The engine finds out by the sector of a line which storey it is part of.
        """
        size = 2 * CLOSET_MARGIN
        left = next_closet(data) - min(0, self.shift[0])
        room = rect(left + CLOSET_MARGIN, 0, size, size)
        sides = (
            (self.lower, room, (Mark.REFERENCE, Mark.ANCHOR)),
            (self.upper, translate(room, *self.shift), (Mark.ANCHOR, Mark.REFERENCE)),
        )
        for area, outline, marks in sides:
            lines = add_loop(data, sectors[area], outline, "-")
            for line, plane, mark in zip(lines, Plane, marks, strict=False):
                action = site.number_action(self._action(plane, mark))
                data.format.set_action(line, action, AT_LOAD)

    def _action(self, plane: Plane, mark: Mark) -> Action:
        tag = self.upper if plane is Plane.FLOOR else self.lower
        return Action(
            "Sector_SetPortal", tag=tag, kind=_WALKABLE, plane=plane, mark=mark
        )

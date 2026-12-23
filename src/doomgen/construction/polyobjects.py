"""Blocks that move sideways or turn.

The engine finds such a block in a closed room outside of the map and moves it
to a marker, so that its pivot is where the marker is.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from shapely.affinity import translate
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

from doomgen.construction.areas import Tag
from doomgen.construction.closets import CLOSET_MARGIN, Closet, add_loop, next_closet
from doomgen.engine import THINGS
from doomgen.engine.actions import BY_HAND, Action, IdKind, Trigger
from doomgen.shapes import XY, rect
from doomgen.wad.mapdata import DoomMapData, Linedef

if TYPE_CHECKING:
    from doomgen.construction.finished import FinishedSite


@dataclass(frozen=True)
class Polyobject(Closet):
    """A solid block that moves sideways or turns around its `pivot`."""

    name: Tag
    outline: Polygon
    pivot: XY
    texture: str
    spawn_kind: str
    """The marker that brings it to its place; it says what happens to players."""
    action: Action | None = None
    """What players start by using it."""

    @property
    def line_actions(self) -> Sequence[tuple[Action, Trigger]]:
        return ((self.action, BY_HAND),) if self.action else ()

    @property
    def wall_textures(self) -> Collection[str]:
        return (self.texture,)

    def write(
        self, data: DoomMapData, site: FinishedSite, sectors: Mapping[str, int]
    ) -> None:
        """Add the block in a room of its own, and the markers that move it."""
        number = site.numbers[IdKind.POLYOBJECT][self.name]
        left = self.outline.bounds[0]
        shift = round(next_closet(data) + CLOSET_MARGIN - left), 0
        outline = translate(self.outline, *shift)
        left, bottom, right, top = outline.bounds
        size = right - left + 2 * CLOSET_MARGIN, top - bottom + 2 * CLOSET_MARGIN
        room = rect((left + right) / 2, (bottom + top) / 2, *size)

        sector = data.add_sector()
        add_loop(data, sector, orient(room, -1), "-")
        lines = add_loop(data, sector, orient(outline, 1), self.texture)
        if self.action:
            action = site.number_action(self.action)
            for line in lines:
                data.format.set_action(line, action, BY_HAND)
        # The engine replaces the action of the first line, so that is a short side.
        first = min(lines, key=lambda line: _length(data, line))
        start = Action("Polyobj_StartLine", arg0=number)
        first.special, first.args = start.number, start.numbers

        anchor = self.pivot[0] + shift[0], self.pivot[1] + shift[1]
        data.add_thing(*anchor, THINGS["PolyAnchor"], angle=number)
        data.add_thing(*self.pivot, THINGS[self.spawn_kind], angle=number)


def _length(data: DoomMapData, line: Linedef) -> float:
    start, end = data.vertices[line.start_vertex], data.vertices[line.end_vertex]
    return math.dist((start.x, start.y), (end.x, end.y))

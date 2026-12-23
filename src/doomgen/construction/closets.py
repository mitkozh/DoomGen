"""Closed rooms outside of the map, which only the engine uses."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from shapely.geometry import Polygon

from doomgen.engine.actions import AT_LOAD, Action, Trigger
from doomgen.engine.specials import LinedefFlags
from doomgen.problems import Owner
from doomgen.shapes import XY
from doomgen.wad.mapdata import DoomMapData, Linedef

if TYPE_CHECKING:
    from doomgen.construction.finished import FinishedSite

CLOSET_MARGIN = 32
"""Space around a closet, and around what is in it."""


@dataclass(frozen=True)
class Closet(ABC):
    """A room outside of the map for something that the engine cannot do in it."""

    owner: Owner

    @property
    def line_actions(self) -> Sequence[tuple[Action, Trigger]]:
        """The actions of its lines, with what starts them."""
        return ()

    @property
    def flats(self) -> Collection[str]:
        """The textures on floors and ceilings that players get to see."""
        return ()

    @property
    def wall_textures(self) -> Collection[str]:
        """The textures on walls that players get to see."""
        return ()

    @abstractmethod
    def write(
        self, data: DoomMapData, site: FinishedSite, sectors: Mapping[str, int]
    ) -> None:
        """Add it to the right of everything else; `sectors` are those of the areas."""


@dataclass(frozen=True)
class Starter(Closet):
    """A closet with a line that starts an action when the map does."""

    action: Action
    direction: XY = (2 * CLOSET_MARGIN, 0)
    """From the start of the line to its end, which some actions use."""

    @property
    def line_actions(self) -> Sequence[tuple[Action, Trigger]]:
        return ((self.action, AT_LOAD),)

    def write(
        self, data: DoomMapData, site: FinishedSite, sectors: Mapping[str, int]
    ) -> None:
        action = site.number_action(self.action)
        add_starter(data, data.add_sector(), action, self.direction)


def add_starter(
    data: DoomMapData,
    sector: int,
    action: Action,
    direction: XY = Starter.direction,
    texture: str = "-",
) -> None:
    """Walls around a sector, the first of which starts an action at the start."""
    x, y = direction
    scale = 2 * CLOSET_MARGIN / math.hypot(x, y)
    across = y * scale, -x * scale
    corners = [(0, 0), direction, (x + across[0], y + across[1]), across]
    left = next_closet(data) - min(x for x, _ in corners)
    room = Polygon([(left + x, y) for x, y in corners])
    first, *_ = add_loop(data, sector, room, texture)
    data.format.set_action(first, action, AT_LOAD)


def next_closet(data: DoomMapData) -> float:
    """The left side of a new closet, to the right of everything else."""
    return max(vertex.x for vertex in data.vertices) + CLOSET_MARGIN


def add_loop(
    data: DoomMapData, sector: int, outline: Polygon, texture: str
) -> list[Linedef]:
    """Walls around an outline; those of a clockwise one face inwards."""
    corners = [data.add_vertex(x, y) for x, y in outline.exterior.coords[:-1]]
    lines = []
    for start, end in zip(corners, corners[1:] + corners[:1], strict=True):
        side = data.add_sidedef(sector, middle_texture=texture)
        index = data.add_linedef(start, end, side, flags=LinedefFlags.BLOCKING)
        lines.append(data.linedefs[index])
    return lines

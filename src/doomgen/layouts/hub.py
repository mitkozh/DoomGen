"""A room in the middle with others around it."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Annotated

import numpy as np
from shapely.geometry import Polygon

from doomgen.construction.areas import Point
from doomgen.defaults import PASSAGE_WIDTH
from doomgen.engine.limits import Length, Number
from doomgen.layouts.rooms import RoomLayout, RoomPlan
from doomgen.shapes import regular_polygon
from doomgen.storage import AtLeast, InvalidValue


@dataclass(frozen=True)
class HubAndSpokes(RoomLayout):
    """A room in the middle, `room 0`, that leads to all others around it.

    These start with `room 1` on the right and go around to the left. With `loops`,
    some lead to the next one as well.
    """

    spokes: Annotated[int, AtLeast(3)]
    """How many rooms there are around the middle."""
    hub: Length = 512
    """Width of the room in the middle, which has one wall for each of the others."""
    depth: Length = 384
    """From the inner to the outer wall of the others."""
    at: Point = (0, 0)
    """The middle of everything."""
    gap: Number = field(default=PASSAGE_WIDTH, kw_only=True)

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.hub < (needed := self._smallest_hub()):
            message = f"needs at least {needed} for walls as wide as the passages"
            raise InvalidValue(("hub", message))

    def plan(self, rng: np.random.Generator) -> RoomPlan:
        names = [f"{self.name} {number}" for number in range(self.spokes + 1)]
        inner = self.hub / 2 + self.gap
        outer = inner + self.depth
        around = self._polygon(outer).difference(self._polygon(inner))
        outlines = {names[0]: self._polygon(self.hub / 2)}
        corners = self._polygon(2 * outer).exterior.coords
        for name, ends in zip(names[1:], pairwise(corners), strict=True):
            sector = Polygon([self.at, *ends]).buffer(-self.gap / 2, join_style="mitre")
            outlines[name] = around.intersection(sector)
        spokes = [(names[0], name) for name in names[1:]]
        sides = [*pairwise(names[1:]), (names[1], names[-1])]
        return RoomPlan(outlines, [*spokes, *sides], spokes)

    def _smallest_hub(self) -> int:
        """The smallest hub with room for a passage in every wall.

        One unit is for corners, which are on whole units.
        """
        turn = math.pi / self.spokes
        lost = max(0, self.gap / math.cos(turn) - 2 * self.gap * math.tan(turn))
        return math.ceil((self.width + lost + 1) / math.tan(turn))

    def _polygon(self, distance: float) -> Polygon:
        """One wall for each room around, all this far from the middle."""
        turn = 180 / self.spokes
        radius = distance / math.cos(math.radians(turn))
        return regular_polygon(*self.at, radius, self.spokes, -turn)

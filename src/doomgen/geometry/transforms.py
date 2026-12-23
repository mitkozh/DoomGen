"""Turning, flipping and moving outlines."""

from __future__ import annotations

import math
from dataclasses import dataclass

from shapely.affinity import affine_transform
from shapely.geometry import Point

from doomgen.shapes import XY, Region


@dataclass(frozen=True)
class Transform:
    """Flips shapes left to right, turns them around a `center` and moves them."""

    angle: float = 0
    is_flipped: bool = False
    center: XY = (0, 0)
    shift: XY = (0, 0)

    def region(self, region: Region) -> Region:
        moved: Region = affine_transform(region, self._matrix)
        return moved

    def point(self, point: XY) -> XY:
        moved = affine_transform(Point(point), self._matrix)
        return moved.x, moved.y

    def direction(self, angle: float) -> int:
        """Where something that looks this way looks afterwards, in degrees."""
        return round((180 - angle if self.is_flipped else angle) + self.angle) % 360

    @property
    def _matrix(self) -> list[float]:
        """The factors and offsets that `affine_transform` takes."""
        turn = math.radians(self.angle)
        cos, sin = round(math.cos(turn), 12), round(math.sin(turn), 12)
        flip = -1 if self.is_flipped else 1
        (x, y), (dx, dy) = self.center, self.shift
        a, b, c, d = flip * cos, -sin, flip * sin, cos
        return [a, b, c, d, x + dx - a * x - b * y, y + dy - c * x - d * y]

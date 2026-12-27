"""The middle of a room, clear of its walls."""

from __future__ import annotations

import shapely
from shapely.geometry import Polygon

from doomgen.shapes import Region, polygons, regular_polygon, snap

MAX_CORNERS = 8
"""Rooms with more, such as caves, get an octagon in their middle."""


def inset(room: Region, margin: float) -> Polygon | None:
    """The largest space at least `margin` away from all walls, or None.

    It is in one piece and does not have more corners than an octagon.
    """
    pieces = polygons(room.buffer(-margin, join_style="mitre"))
    largest = max(pieces, key=lambda piece: piece.area, default=None)
    if largest is None:
        return None
    if len(largest.exterior.coords) > MAX_CORNERS + 1 or largest.interiors:
        radius = shapely.maximum_inscribed_circle(largest)
        x, y = radius.coords[0]
        corner = 180 / MAX_CORNERS
        largest = regular_polygon(x, y, radius.length, MAX_CORNERS, corner)
    found = polygons(snap(largest))
    return found[0] if found else None

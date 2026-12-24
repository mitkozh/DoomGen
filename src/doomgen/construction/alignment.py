"""Lining up textures on walls that consist of several lines."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass

from doomgen.engine.limits import MAP_MAX_COORD
from doomgen.engine.specials import LinedefFlags
from doomgen.wad.mapdata import DoomMapData, Linedef, Sidedef, Vertex

CORNER = math.radians(45)


@dataclass(eq=False, slots=True)
class _Face:
    """One side of a line, from left to right as seen from its sector."""

    side: Sidedef
    start: Vertex
    end: Vertex
    textures: set[str]
    is_movable: bool = False
    opposite: _Face | None = None

    @property
    def length(self) -> float:
        return math.dist((self.start.x, self.start.y), (self.end.x, self.end.y))


def align_walls(data: DoomMapData, lines: Sequence[Linedef]) -> None:
    """Let textures continue from line to line, also above and below openings."""
    movable = _find_movable(data, lines)
    _anchor_textures(data, lines, movable)
    for run in _find_runs(_create_faces(data, lines, movable)):
        distance = 0.0
        for face in run:
            face.side.x_offset = round(distance) % (MAP_MAX_COORD + 1)
            distance += face.length


def _anchor_textures(
    data: DoomMapData, lines: Sequence[Linedef], movable: set[int]
) -> None:
    """Set the flags that decide at which height textures start."""
    walls = {
        (side.sector, side.middle_texture)
        for line in lines
        if line.back_sidedef < 0
        for side in [data.sidedefs[line.front_sidedef]]
    }
    movable = movable | {i for i, sector in enumerate(data.sectors) if sector.tag}
    for line in lines:
        front = data.sidedefs[line.front_sidedef]
        if line.back_sidedef < 0:
            if data.sectors[front.sector].is_closed:
                line.flags |= LinedefFlags.LOWER_UNPEGGED
            continue

        back = data.sidedefs[line.back_sidedef]
        if movable & {front.sector, back.sector}:
            continue
        for side, other in ((front, back), (back, front)):
            upper, lower = _exposed(data, side, other)
            if (side.sector, upper) in walls:
                line.flags |= LinedefFlags.UPPER_UNPEGGED
            if (side.sector, lower) in walls and side.middle_texture == "-":
                line.flags |= LinedefFlags.LOWER_UNPEGGED


def _create_faces(
    data: DoomMapData, lines: Sequence[Linedef], movable: set[int]
) -> list[_Face]:
    faces = []
    for line in lines:
        start, end = data.vertices[line.start_vertex], data.vertices[line.end_vertex]
        front = data.sidedefs[line.front_sidedef]
        if line.back_sidedef < 0:
            faces.append(_Face(front, start, end, {front.middle_texture} - {"-"}))
            continue
        back = data.sidedefs[line.back_sidedef]
        pair = [
            _Face(
                side,
                *ends,
                {side.middle_texture, *_exposed(data, side, other)},
                other.sector in movable,
            )
            for side, other, ends in (
                (front, back, (start, end)),
                (back, front, (end, start)),
            )
        ]
        for face, opposite in zip(pair, reversed(pair), strict=True):
            face.textures.discard("-")
            face.opposite = opposite
        faces += pair
    return faces


def _find_runs(faces: Sequence[_Face]) -> Iterator[list[_Face]]:
    """Rows of faces along which a texture continues.

    A row that goes round starts at its sharpest corner, which hides the seam.
    """
    leaving = defaultdict(list)
    for face in faces:
        leaving[face.start].append(face)

    following = {}
    corners = {}
    for face in faces:
        if next_face := _find_next(face, leaving):
            following[face] = next_face
            corners[next_face] = abs(_turn(face, next_face))

    unused = set(faces)
    for start in sorted(
        faces, key=lambda face: corners.get(face, math.inf), reverse=True
    ):
        run = []
        current: _Face | None = start
        while current in unused:
            unused.remove(current)
            run.append(current)
            current = following.get(current)
        if run:
            yield run


def _find_next(face: _Face, leaving: Mapping[Vertex, list[_Face]]) -> _Face | None:
    """The face that continues a texture of `face`, if needed past openings.

    Every side of a door or lift has its own picture.
    """
    current = face
    for _ in leaving[face.end]:
        candidates = [
            other
            for other in leaving[face.end]
            if other.side.sector == current.side.sector
        ]
        if not candidates:
            return None
        nearest = min(candidates, key=lambda other: _turn(current, other))
        if nearest.textures & face.textures:
            is_corner = abs(_turn(face, nearest)) > CORNER
            return None if is_corner and nearest.is_movable else nearest
        if nearest.opposite is None:
            return None
        current = nearest.opposite
    return None


def _turn(face: _Face, following: _Face) -> float:
    """Angle between two faces, negative for turns to the right."""
    x1, y1 = face.end.x - face.start.x, face.end.y - face.start.y
    x2, y2 = following.end.x - following.start.x, following.end.y - following.start.y
    return math.atan2(x1 * y2 - y1 * x2, x1 * x2 + y1 * y2)


def _exposed(data: DoomMapData, side: Sidedef, other: Sidedef) -> tuple[str, str]:
    """Visible upper and lower texture, "-" where there is nothing to see."""
    sector, neighbour = data.sectors[side.sector], data.sectors[other.sector]
    is_upper_visible = sector.ceiling_height > neighbour.ceiling_height
    is_lower_visible = sector.floor_height < neighbour.floor_height
    return (
        side.upper_texture if is_upper_visible else "-",
        side.lower_texture if is_lower_visible else "-",
    )


def _find_movable(data: DoomMapData, lines: Sequence[Linedef]) -> set[int]:
    """Indices of the closed sectors and of those behind a line with an action."""
    behind = {
        data.sidedefs[line.back_sidedef].sector
        for line in lines
        if line.special and line.back_sidedef >= 0
    }
    return behind | {i for i, sector in enumerate(data.sectors) if sector.is_closed}

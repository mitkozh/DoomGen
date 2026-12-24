"""Textures continue along walls that consist of several lines."""

from __future__ import annotations

import math

import pytest
from shapely.geometry import box

from doomgen import Area, BuiltMap, Door, Map, Opening, Part, Style, Thing, Voronoi
from doomgen.engine.limits import MAP_MAX_COORD
from doomgen.engine.specials import LinedefFlags
from doomgen.wad.mapdata import Linedef, Sidedef

HALL = Area("hall", box(0, 0, 300, 300))
START = Thing("PLAYER1_START", 150, 150)


def build(*parts: Part, size: int = 1000, **settings) -> BuiltMap:
    return Map((*parts, START), bounds=(-size, -size, size, size), **settings).build()


def walls(built: BuiltMap, name: str) -> list[tuple[Linedef, Sidedef]]:
    """Closed lines around an area."""
    sides = built.data.sidedefs
    return [
        (line, sides[line.front_sidedef])
        for line in built.data.linedefs
        if line.back_sidedef < 0
        and built.data.sectors[sides[line.front_sidedef].sector] is built.sector(name)
    ]


def seams(built: BuiltMap, name: str) -> list[tuple[int, int]]:
    """Corners at which the texture of an area's walls does not continue."""
    vertices = built.data.vertices
    offsets = {line.start_vertex: side.x_offset for line, side in walls(built, name)}
    found = []
    for line, side in walls(built, name):
        start, end = vertices[line.start_vertex], vertices[line.end_vertex]
        expected = side.x_offset + math.dist((start.x, start.y), (end.x, end.y))
        if abs(offsets[line.end_vertex] - expected) > 1:
            found.append((end.x, end.y))
    return found


@pytest.mark.filterwarnings("ignore:.*cannot be reached")
def test_the_only_seam_of_a_split_wall_is_in_a_corner():
    built = build(HALL, Area("closet", box(100, 300, 200, 400)))

    assert len(walls(built, "hall")) == 6
    (seam,) = seams(built, "hall")
    assert seam in {(0, 0), (0, 300), (300, 0), (300, 300)}


def test_textures_continue_along_uneven_walls():
    built = build(HALL, geometry=Voronoi())

    assert len(walls(built, "hall")) > 4
    assert len(seams(built, "hall")) == 1


def test_offsets_fit_in_the_map():
    built = build(Area("plain", box(0, 0, 15000, 15000)), size=16000)

    offsets = [side.x_offset for _, side in walls(built, "plain")]
    assert 15000 < max(offsets) <= MAP_MAX_COORD


@pytest.mark.parametrize("tag", [0, 7])
def test_openings_line_up_with_walls_unless_they_move(tag):
    hatch = Area("hatch", box(100, 300, 200, 400), floor=16, ceiling=80, tag=tag)
    built = build(HALL, hatch, Opening("hall", "hatch"))

    (line,) = built.lines("hall", "hatch")
    unpegged = LinedefFlags.UPPER_UNPEGGED | LinedefFlags.LOWER_UNPEGGED
    assert line.flags & unpegged == (0 if tag else unpegged)


def test_step_textures_stay_at_the_top_of_the_step():
    step = Area("step", box(100, 300, 200, 400), 16, style=Style(lower_texture="STEP1"))
    built = build(HALL, step, Opening("hall", "step"))

    (line,) = built.lines("hall", "step")
    assert not line.flags & LinedefFlags.LOWER_UNPEGGED


def test_every_side_of_a_door_shows_the_whole_picture():
    built = build(HALL, Area("vault", box(0, 300, 300, 500)), Door("hall", "vault"))

    lines = [*built.lines("hall", "hall-vault"), *built.lines("vault", "hall-vault")]
    offsets = [built.data.sidedefs[line.front_sidedef].x_offset for line in lines]
    assert len(lines) == 6 and not any(offsets)


def test_door_frames_do_not_move_with_the_door():
    vault = Area("vault", box(0, 300, 300, 500))
    built = build(HALL, vault, Door("hall", "vault", width=300))

    for name, is_still in (("hall-vault", True), ("hall", False)):
        flags = [
            line.flags & LinedefFlags.LOWER_UNPEGGED for line, _ in walls(built, name)
        ]
        assert flags and all(map(bool, flags)) == is_still

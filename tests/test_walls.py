"""The lines between areas of a finished map."""

from __future__ import annotations

from collections import Counter

import pytest
from shapely.geometry import Point

from doomgen import Area, Map, Opening, Style, Thing, circle, rect
from doomgen.engine.specials import LinedefFlags
from doomgen.wad.mapdata import DoomMapData

START = Thing("PLAYER1_START", -400, -400)
ROOM = Area("room", rect(0, 0, 1000, 1000))
CORE = Area("core", rect(0, 0, 128, 128), must_reach=False)


def build(*parts, **settings) -> DoomMapData:
    return Map((*parts, START), **settings).build().data


def is_closed_and_complete(data: DoomMapData) -> bool:
    """Whether no line is a point, every wall goes on and every sector has sides."""
    lines = [(line.start_vertex, line.end_vertex) for line in data.linedefs]
    ends = Counter(end for line in lines for end in line)
    return (
        all(start != end for start, end in lines)
        and min(ends.values()) >= 2
        and {side.sector for side in data.sidedefs} == set(range(len(data.sectors)))
    )


def test_a_room_has_four_walls():
    data = build(ROOM)

    assert len(data.linedefs) == 4
    assert all(line.back_sidedef == -1 for line in data.linedefs)
    assert all(line.flags & LinedefFlags.BLOCKING for line in data.linedefs)


def test_round_walls_follow_the_circle():
    shape = circle(0, 0, 700, segments=32)

    data = build(Area("round", shape))

    assert len(data.linedefs) == 32
    assert all(
        shape.exterior.distance(Point(corner.x, corner.y)) <= 1
        for corner in data.vertices
    )


def test_openings_have_textures_for_when_floors_or_ceilings_move():
    data = build(ROOM, CORE, Opening("room", "core"))

    open_lines = [line for line in data.linedefs if line.back_sidedef >= 0]
    assert len(open_lines) == 4
    for line in open_lines:
        assert line.flags & LinedefFlags.TWO_SIDED
        for side in (line.front_sidedef, line.back_sidedef):
            assert data.sidedefs[side].lower_texture != "-"
            assert data.sidedefs[side].upper_texture != "-"


def test_touching_areas_without_an_opening_have_a_wall_on_both_sides():
    data = build(ROOM, CORE)

    assert len(data.linedefs) == 4 + 2 * 4
    assert all(line.back_sidedef == -1 for line in data.linedefs)


def test_areas_show_their_own_texture():
    data = build(
        ROOM,
        Area("inner", CORE.outline, style=Style(wall_texture="BROWN1")),
        Opening("room", "inner"),
    )

    textures = Counter(side.lower_texture for side in data.sidedefs)
    assert textures["BROWN1"] == 4


@pytest.mark.parametrize("seed", range(3))
def test_overlapping_circles_give_complete_walls(seed):
    ponds = [
        Area(f"pond {n}", circle(-300 + 200 * n, 37 * n + seed, 110, segments=20))
        for n in range(4)
    ]

    assert is_closed_and_complete(
        build(ROOM, *ponds, *(Opening("room", pond.name) for pond in ponds))
    )


def test_huge_maps_have_complete_walls():
    assert is_closed_and_complete(build(Area("sea", rect(0, -400, 40000, 512))))

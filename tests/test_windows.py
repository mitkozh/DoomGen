"""Windows between areas."""

from __future__ import annotations

from dataclasses import replace

import pytest
from shapely.geometry import box

from doomgen import Area, Door, Grate, Map, Part, Style, Thing, Voronoi, Window
from doomgen.engine.limits import MAX_STEP_HEIGHT
from doomgen.engine.specials import LinedefFlags

HALL = Area("hall", box(0, -160, 256, 160), style=Style(wall_texture="BROWN1"))
YARD = Area("yard", box(256, -160, 512, 160), 16, 200, Style(wall_texture="STONE2"))
START = Thing("PLAYER1_START", 60, 0)


def make(*parts: Part, yard: Area = YARD, **settings) -> Map:
    bounds = (0, -200, 512, 200)
    return Map((HALL, yard, START, *parts), bounds=bounds, **settings)


def problems(*parts: Part, **settings) -> list[str]:
    return [str(problem) for problem in make(*parts, **settings).problems()]


@pytest.mark.parametrize("geometry", [None, Voronoi(cells=200)])
def test_windows_stop_players(geometry):
    settings = {"geometry": geometry} if geometry else {}
    built = make(Window("hall", "yard"), **settings).build()

    lines = built.lines("hall", "hall-yard") + built.lines("yard", "hall-yard")
    assert lines and all(line.flags & LinedefFlags.BLOCKING for line in lines)
    assert built.plan.reachable("PLAYER1_START") == {"hall"}


def test_the_hole_is_above_the_higher_floor():
    hole = make(Window("hall", "yard")).build().sector("hall-yard")
    assert (hole.floor_height, hole.ceiling_height) == (48, 112)
    assert hole.floor_height - YARD.floor > MAX_STEP_HEIGHT


def test_the_hole_ends_at_the_lower_ceiling():
    hole = make(Window("hall", "yard", sill=40, height=200)).build().sector("hall-yard")
    assert (hole.floor_height, hole.ceiling_height) == (56, 128)


@pytest.mark.parametrize("sill", [None, "SUPPORT2"])
def test_the_wall_around_it_is_that_of_the_room(sill):
    style = replace(Window.style, lower_texture=sill)
    built = make(Window("hall", "yard", style=style)).build()

    for area in (HALL, YARD):
        index = built.sector_indices[area.name]
        sides = [
            side
            for line in built.lines(area.name, "hall-yard")
            for number in (line.front_sidedef, line.back_sidedef)
            if (side := built.data.sidedefs[number]).sector == index
        ]
        wall = area.style.wall_texture
        assert {(side.upper_texture, side.lower_texture) for side in sides} == {
            (wall, sill or wall)
        }


@pytest.mark.parametrize("bars", [None, "MIDGRATE"])
def test_bars(bars):
    built = make(Window("hall", "yard", bars=bars)).build()
    sides = [
        built.data.sidedefs[number]
        for line in built.lines("hall", "hall-yard")
        for number in (line.front_sidedef, line.back_sidedef)
    ]
    assert {side.middle_texture for side in sides} == {bars or "-"}


class TestGrates:
    def test_only_blocking_ones_stop_players(self):
        plans = [
            make(Grate("hall", "yard", "STARTAN3", is_blocking=blocks), yard=yard)
            for blocks, yard in ((True, replace(YARD, must_reach=False)), (False, YARD))
        ]
        reached = [plan.plan().reachable("PLAYER1_START") for plan in plans]

        assert reached == [{"hall"}, {"hall", "yard"}]
        assert all(plan.problems() == () for plan in plans)

    def test_they_hang_all_over_the_border(self):
        built = make(Grate("hall", "yard")).build()
        lines = built.lines("hall", "yard")
        sides = [built.data.sidedefs[line.back_sidedef] for line in lines]

        assert {side.middle_texture for side in sides} == {"MIDGRATE"}
        assert all(line.flags & LinedefFlags.BLOCKING for line in lines)


@pytest.mark.parametrize(
    "part, message",
    [
        (Window("hall", "yard", sill=112), "has no opening"),
        (Window("hall", "yard", height=0), "has no opening"),
        (Window("hall", "yrad"), "Did you mean 'yard'?"),
        (Window("hall", "yard", bars="MIDGRAT"), "unknown texture 'MIDGRAT'"),
        (Grate("hall", "yard", "MIDGRAT"), "unknown texture 'MIDGRAT'"),
    ],
)
def test_mistakes_are_reported(part, message):
    assert message in problems(part, yard=replace(YARD, must_reach=False))[0]


def test_players_can_be_kept_out_without_bars():
    grate = Grate("hall", "yard", texture="-")

    assert problems(grate, yard=replace(YARD, must_reach=False)) == []


def test_windows_need_touching_areas():
    far = replace(YARD, outline=box(300, -160, 512, 160))
    assert "the areas do not touch" in problems(Window("hall", "yard"), yard=far)[0]


def test_windows_go_next_to_doors():
    parts = Door("hall", "yard", width=64), Window("hall", "yard", 64, name="window")
    built = make(*parts).build()

    assert built.lines("hall", "window") and built.lines("yard", "window")
    assert problems(*parts) == []


def test_round_trip_is_lossless():
    saved = make(Window("hall", "yard", bars="MIDGRATE", sill=16))
    assert Map.from_json(saved.to_json()) == saved

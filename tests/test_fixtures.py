"""Exits and switches."""

from __future__ import annotations

from dataclasses import replace

import pytest
from shapely.geometry import Point, box

from doomgen import (
    Action,
    Area,
    Exit,
    Map,
    Obstacles,
    Part,
    ScatteredThings,
    Style,
    Switch,
    Thing,
    Voronoi,
    circle,
)

LEAVE = Action("Exit_Normal")
HALL = Area("hall", box(0, 0, 512, 512), 16, 256, Style(light_level=200))
START = Thing("PLAYER1_START", 32, 32)


def make(*parts: Part, hall: Area = HALL, **settings) -> Map:
    return Map((hall, START, *parts), bounds=(0, 0, 512, 512), **settings)


def problems(*parts: Part, **settings) -> list[str]:
    return [str(problem) for problem in make(*parts, **settings).problems()]


@pytest.mark.parametrize(
    "part, line_type",
    [
        (Exit("hall"), 52),
        (Exit("hall", action=Action("Exit_Secret")), 124),
        (Switch("hall", action=LEAVE), 11),
        (Switch("hall", action=Action("Exit_Secret")), 51),
    ],
)
@pytest.mark.parametrize("geometry", [None, Voronoi(cells=200)])
def test_every_side_starts_the_action_from_outside(part, line_type, geometry):
    built = make(part, **({"geometry": geometry} if geometry else {})).build()

    lines = built.lines("hall", part.default_name)
    fronts = {built.data.sidedefs[line.front_sidedef].sector for line in lines}
    assert len(lines) == 4 and {line.special for line in lines} == {line_type}
    assert fronts == {built.sector_indices["hall"]}


def test_exits_are_part_of_the_floor():
    hall = replace(HALL, special=9, tag=5)
    sector = make(Exit("hall"), hall=hall).build().sector("hall-exit")

    assert (sector.floor_height, sector.ceiling_height) == (16, 256)
    assert (sector.floor_texture, sector.light_level) == ("FLAT22", 200)
    assert (sector.special, sector.tag) == (0, 5)


@pytest.mark.parametrize("ceiling, top", [(256, 144), (100, 100)])
def test_switches_are_pillars_with_one_picture_on_every_side(ceiling, top):
    hall = replace(HALL, ceiling=ceiling)
    built = make(Switch("hall", action=LEAVE), hall=hall).build()

    assert built.sector("hall-switch").floor_height == top
    sides = [
        built.data.sidedefs[line.front_sidedef]
        for line in built.lines("hall", "hall-switch")
    ]
    assert {(side.lower_texture, side.x_offset) for side in sides} == {("SW1COMP", 0)}


@pytest.mark.parametrize("part", [Exit("hall"), Switch("hall", action=LEAVE)])
@pytest.mark.parametrize("seed", range(4))
def test_spots_leave_room_for_everything_else(part, seed):
    crowd = Obstacles("hall", 3), part, ScatteredThings("MEDIKIT", "hall", 5)
    whole = make(*crowd, seed=seed)
    built = whole.build()

    square = built.plan.region(part.default_name)
    assert whole.problems() == ()
    assert HALL.outline.boundary.distance(square) > 32
    assert not any(square.covers(Point(t.x, t.y)) for t in built.data.things)
    reached = built.plan.reachable("PLAYER1_START")
    assert (part.default_name in reached) == isinstance(part, Exit)


def test_obstacles_leave_room_for_what_comes_after_them():
    level = make(Obstacles("hall", 4), Exit("hall", at=(144, 144)))

    assert level.plan().region("hall-exit").area == 64 * 64


def test_spots_depend_on_the_seed_and_match_the_floor_texture():
    corners = {
        make(Exit("hall"), seed=seed).build().plan.region("hall-exit").bounds[:2]
        for seed in range(12)
    }
    assert len(corners) > 4
    assert all(x % 64 == y % 64 == 0 for x, y in corners)


def test_small_areas_give_up_the_room_to_walk_around():
    closet = Area("closet", box(400, 400, 490, 480))
    built = make(closet, Exit("closet")).build()
    assert built.plan.region("closet-exit").area == 64 * 64


class TestWallSwitches:
    def test_they_are_flat_on_the_closest_wall(self):
        switch = Switch("hall", near=(500, 200), action=LEAVE, on_wall=True)
        plan = make(switch).plan()

        assert plan.region("hall-switch").bounds == (504, 168, 512, 232)

    @pytest.mark.parametrize("seed", range(5))
    def test_the_seed_picks_a_wall(self, seed):
        hall = replace(HALL, outline=circle(256, 256, 250, segments=12))
        start = Thing("PLAYER1_START", 256, 256)
        switch = Switch("hall", action=LEAVE, on_wall=True, size=32)
        arena = Map((hall, start, switch), seed=seed)
        walls = arena._site.walls("hall-switch")

        assert arena.problems() == ()
        assert walls.length >= 31

    def test_short_walls_have_no_space(self):
        switch = Switch("hall", action=LEAVE, on_wall=True, size=600)

        assert "no wall of 'hall' is long enough" in problems(switch)[0]


def test_spots_can_be_chosen():
    built = make(Exit("hall", (300, 200), 32)).build()
    assert built.plan.region("hall-exit").bounds == (284, 184, 316, 216)


@pytest.mark.parametrize(
    "near, bounds", [((300, 200), (284, 184, 316, 216)), ((0, 600), (1, 479, 33, 511))]
)
def test_the_closest_spot_is_taken_if_there_is_no_room(near, bounds):
    built = make(Exit("hall", near=near, size=32)).build()
    assert built.plan.region("hall-exit").bounds == bounds


@pytest.mark.parametrize(
    "part, message",
    [
        (Exit("hall", (500, 200)), "does not fit in 'hall'. Move or shrink it."),
        (Exit("hall", size=600), "does not fit in 'hall'. Move or shrink it."),
        (Exit("hall", (40, 40)), "a player starts on it. Move one of them."),
        (Exit("hall", texture="FLAT222"), "unknown texture 'FLAT222'"),
    ],
)
def test_mistakes_are_reported(part, message):
    [problem] = problems(part)
    assert problem.startswith(f"{type(part).__name__} {part.default_name}: {message}")


def test_unknown_areas_are_reported():
    [problem] = problems(Exit("hal"))
    assert "Did you mean 'hall'?" in problem


@pytest.mark.parametrize("part", [Exit("hall", (96, 96)), Switch("hall", action=LEAVE)])
def test_round_trip_is_lossless(part):
    assert Map.from_json(make(part).to_json()) == make(part)

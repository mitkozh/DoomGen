"""Pieces of areas that crush, carry or hold water."""

from __future__ import annotations

from dataclasses import replace

import pytest
from shapely.geometry import box

from doomgen import (
    Action,
    Area,
    Bridge,
    Conveyor,
    Crusher,
    Engine,
    Held,
    Map,
    Openings,
    Part,
    Switch,
    Thing,
    Trigger,
    Water,
    Zone,
)
from doomgen.engine import LINE_TYPES, THINGS
from doomgen.storage import InvalidValue

HALL = Area("hall", box(0, 0, 512, 256))
START = Thing("PLAYER1_START", 64, 64)
MIDDLE = box(192, 0, 320, 256)


def make(*parts: Part, **settings) -> Map:
    return Map((HALL, *parts, START), **settings)


@pytest.mark.parametrize("engine", ["vizdoom", "boom", "vanilla"])
def test_crushers_start_when_somebody_comes(engine):
    crusher = Crusher("hall", MIDDLE, trigger=Trigger("Cross", repeats=True))
    built = make(crusher, engine=engine).build()
    lines = built.lines("hall", "hall-crusher")

    assert {LINE_TYPES[line.special].action for line in lines} == {
        "Ceiling_CrushAndRaiseDist"
    }


def test_switches_can_start_crushers():
    start = Action("Ceiling_CrushAndRaiseDist", tag="press")
    room = Area("press", box(512, 0, 768, 256), tag="press")
    switch = Switch("hall", action=start)

    assert make(room, Openings(), switch).problems() == ()


class TestConveyors:
    @pytest.mark.parametrize(
        "angle, direction", [(0, (96, 0)), (90, (0, 96)), (225, (-68, -68))]
    )
    def test_a_line_shows_where_it_goes(self, angle, direction):
        data = make(Conveyor("hall", angle, 3, MIDDLE)).build().data
        [line] = [line for line in data.linedefs if line.special]
        start, end = data.vertices[line.start_vertex], data.vertices[line.end_vertex]

        assert (end.x - start.x, end.y - start.y) == direction

    def test_only_the_piece_moves(self):
        parts = replace(HALL, tag="floor"), Conveyor("hall", 90, 3, MIDDLE), START
        built = Map(parts).build()

        assert built.sector("hall").tag != built.sector("hall-conveyor").tag

    @pytest.mark.parametrize("speed", [0, 0.01, 1100])
    def test_lines_only_set_some_speeds(self, speed):
        with pytest.raises(InvalidValue, match="speed"):
            Conveyor("hall", 0, speed)

    @pytest.mark.parametrize("angle", range(0, 360, 15))
    def test_the_slowest_one_has_a_line(self, angle):
        data = make(Conveyor("hall", angle, 1 / 32)).build().data
        points = [(vertex.x, vertex.y) for vertex in data.vertices]

        assert all(
            points[line.start_vertex] != points[line.end_vertex]
            for line in data.linedefs
        )


class TestWater:
    POOL = Area("pool", box(512, 0, 900, 256), floor=-96)

    def test_players_swim_out_of_deep_water(self):
        dry = make(self.POOL, Openings())
        full = make(self.POOL, Openings(), Water("pool", surface=-16))

        assert "hall" not in dry.plan().reachable("pool")
        assert full.problems() == ()
        assert "hall" in full.plan().reachable("pool")

    def test_only_a_piece_can_have_water(self):
        water = Water("hall", 32, MIDDLE)
        plan = make(water).plan()

        assert plan.region("hall-water").equals(MIDDLE)
        assert plan.can_see((64, 128), (450, 128))

    @pytest.mark.parametrize("surface", [0, 200])
    def test_the_surface_is_in_the_area(self, surface):
        [problem] = make(Water("hall", surface)).problems()

        assert "not between floor and ceiling" in problem.message

    def test_boom_only_takes_textures_for_floors(self):
        water = Water("hall", 32, texture="STARTAN3")
        [problem] = make(water, engine=Engine.BOOM).problems()

        assert problem.message == "'STARTAN3' is only for walls in boom"


def test_glass_can_be_seen_through():
    data = make(Bridge("hall", MIDDLE, 64, opacity=100)).build().data

    assert (1, 0, 100) in {line.args[1:4] for line in data.linedefs}


class TestWholeAreas:
    def test_the_area_keeps_its_name(self):
        light = Action("Light_ChangeToValue", tag="hall", value=255)
        built = make(Zone("hall", enter=light, tag="hall")).build()
        things = [thing.type for thing in built.data.things]

        assert built.plan.areas == ("hall",)
        assert THINGS["SecActEnter"] in things

    def test_conditions_name_the_area(self):
        assert make(Zone("hall")).plan().reachable("PLAYER1_START") == {"hall"}
        assert Held(("hall",)).tags() == ()


@pytest.mark.parametrize(
    "part",
    [
        Crusher("hall", MIDDLE),
        Conveyor("hall", 90),
        Water("hall", 32),
        Zone("hall"),
    ],
)
def test_round_trip_is_lossless(part):
    assert Map.from_json(make(part).to_json()) == make(part)

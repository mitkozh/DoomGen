"""Single walls, mirrors and skies."""

from __future__ import annotations

import pytest

from doomgen import (
    Action,
    Area,
    Engine,
    Horizon,
    Map,
    Mirror,
    Openings,
    Skybox,
    Style,
    Switch,
    Thing,
    Voronoi,
    Wall,
    rect,
)
from doomgen.engine import ACTIONS, THINGS
from doomgen.engine.specials import LinedefFlags
from doomgen.wad.formats import HEXEN
from tests.test_map import DEPOT, HALL, START, make

MIRROR, HORIZON = 336, 337
"""Line types in the format of Doom, as ZDoom numbers them."""

PANEL = Wall("hall", (0, 128), 64, "COMPUTE2")


def lines_with(built, texture):
    data = built.data
    return [
        line
        for line in data.linedefs
        if data.sidedefs[line.front_sidedef].middle_texture == texture
    ]


def ends(data, line):
    vertices = data.vertices[line.start_vertex], data.vertices[line.end_vertex]
    return {(vertex.x, vertex.y) for vertex in vertices}


@pytest.mark.parametrize("engine", Engine)
def test_only_a_piece_of_the_wall_changes(engine):
    top = HALL.outline.bounds[3]
    built = make(HALL, START, Wall("hall", (0, top), 64, "COMPUTE2"), engine=engine)
    built = built.build()
    [line] = lines_with(built, "COMPUTE2")

    assert ends(built.data, line) == {(-32, top), (32, top)}
    assert len(built.data.linedefs) == 6


def test_the_other_side_of_a_wall_stays_the_same():
    built = make(HALL, DEPOT, START, Wall("hall", (999, 0), 32, "COMPUTE2"))
    built = built.build()
    [line] = lines_with(built, "COMPUTE2")
    same_place = [
        other
        for other in built.data.linedefs
        if ends(built.data, other) == ends(built.data, line)
    ]

    assert len(same_place) == 2


def test_walls_start_actions():
    leave = Wall("depot", texture="SW1BRCOM", action=Action("Exit_Normal"))
    closed = make(HALL, DEPOT, START, leave)

    assert "players cannot get there" in {p.message for p in closed.problems()}
    assert make(HALL, DEPOT, START, leave, Openings()).problems() == ()


def test_walls_are_not_always_long_enough():
    [problem] = make(HALL, START, Wall("hall", width=5000)).problems()

    assert problem.message == "no free wall of 'hall' is long enough"


def test_walls_leave_others_as_they_are():
    parts = PANEL, Mirror("hall", (0, 128), 64), Horizon("hall", (0, 128), 32)
    built = make(HALL, START, *parts).build()
    specials = [line.special for line in built.data.linedefs]

    assert len(lines_with(built, "COMPUTE2")) == 1
    assert (specials.count(MIRROR), specials.count(HORIZON)) == (1, 1)


def test_walls_fit_exactly_between_others():
    room = Area("hall", rect(0, 0, 192, 64))
    walls = [Wall("hall", (x, 32), 64, "COMPUTE2") for x in (-64, 64, 0)]
    built = make(room, Thing("PLAYER1_START", 0, 0), *walls).build()
    found = [ends(built.data, line) for line in lines_with(built, "COMPUTE2")]

    assert sorted(min(points) for points in found) == [(-96, 32), (-32, 32), (32, 32)]


def test_irregular_walls_change_as_a_whole():
    built = make(
        HALL, START, Wall("hall", width=8, texture="COMPUTE2"), geometry=Voronoi()
    )

    assert len(lines_with(built.build(), "COMPUTE2")) == 1


def test_fixtures_leave_the_wall_that_is_left():
    parts = Switch("hall", action=Action("Exit_Normal"), on_wall=True), PANEL
    built = make(HALL, START, *parts).build()

    assert lines_with(built, "COMPUTE2")


@pytest.mark.parametrize("engine", [Engine.BOOM, Engine.VANILLA])
@pytest.mark.parametrize("part", [Mirror("hall"), Horizon("hall")])
def test_mirrors_need_zdoom(engine, part):
    assert make(HALL, START, part).problems() == ()
    [problem] = make(HALL, START, part, engine=engine).problems()

    assert "Line_" in problem.message


@pytest.mark.parametrize("engine", [Engine.BOOM, Engine.VANILLA])
def test_other_engines_tell_walls_from_floors(engine):
    part = Wall("hall", texture="AQF001")
    assert make(HALL, START, part).problems() == ()
    [problem] = make(HALL, START, part, engine=engine).problems()

    assert problem.message == f"'AQF001' is only for floors in {engine}"


class TestSkies:
    VISTA = Area("vista", rect(2000, 0, 512, 512), must_reach=False)
    YARD = Area("hall", HALL.outline, style=Style(ceiling_texture="F_SKY1"))

    def test_everywhere(self):
        data = Map((self.YARD, self.VISTA, START, Skybox("vista"))).build().data
        [viewpoint] = [
            thing for thing in data.things if thing.type == THINGS["SkyViewpoint"]
        ]

        assert (viewpoint.x, viewpoint.y, viewpoint.tid) == (2000, 0, 0)

    def test_in_some_areas(self):
        sky = Skybox("vista", ("hall",))
        data = Map((self.YARD, self.VISTA, START, sky)).build().data
        things = {thing.type: thing for thing in data.things}

        viewpoint = things[THINGS["SkyViewpoint"]]
        assert things[THINGS["SkyPicker"]].args[0] == viewpoint.tid > 0


@pytest.mark.parametrize("part", [PANEL, Mirror("hall"), Skybox("hall", ("hall",))])
def test_round_trip_is_lossless(part):
    assert Map.from_json(make(part).to_json()) == make(part)


def test_players_do_not_start_mirrors():
    built = make(HALL, START, Mirror("hall"), format=HEXEN).build()
    [mirror] = [line for line in built.data.linedefs if line.special]

    assert mirror.special == ACTIONS["Line_Mirror"].number
    assert mirror.flags == LinedefFlags.BLOCKING


def test_things_do_not_get_lost():
    built = make(HALL, START, Thing("IMP", 0, 0), PANEL).build()

    assert len(built.data.things) == 2

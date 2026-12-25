"""Places that notice players, and spots for scripts."""

from __future__ import annotations

import pytest
from shapely.geometry import Point

from doomgen import (
    Action,
    Area,
    Door,
    Engine,
    Held,
    Map,
    ScatteredThings,
    SpawnSpots,
    Thing,
    Tripwire,
    Zone,
    rect,
)
from doomgen.engine import THINGS
from tests.test_map import DEPOT, HALL, START, make

PLATE = Zone("hall", rect(-300, 0, 64, 64), name="plate")


class TestZones:
    def test_actions_belong_to_the_floor_of_the_zone(self):
        lights = {
            "enter": Action("Light_ChangeToValue", tag=7, value=255),
            "leave": Action("Light_ChangeToValue", tag=7, value=96),
        }
        room = Area("hall", HALL.outline, tag=7)
        zone = Zone("hall", rect(-300, 0, 64, 64), **lights)
        built = make(room, zone, START).build()
        plan = built.plan

        assert plan.region("hall-zone").bounds == (-332, -32, -268, 32)
        found = {
            thing.type: thing.args[1]
            for thing in built.data.things
            if plan.area_at(thing.x, thing.y) == "hall-zone"
        }
        assert found == {THINGS["SecActEnter"]: 255, THINGS["SecActExit"]: 96}

    def test_a_door_can_wait_for_a_player_on_a_zone(self):
        door = Door("hall", "depot", action=None, tag="gate", needs=(Held(("plate",)),))
        helper = Thing("PLAYER2_START", -600, 200)
        parts = (HALL, DEPOT, PLATE, door, START)

        assert "depot" not in make(*parts).plan().reachable("PLAYER1_START")
        assert "depot" in make(*parts, helper).plan().reachable("PLAYER1_START")

    @pytest.mark.parametrize(
        "part", [Zone("hall", rect(500, 0, 64, 64)), Zone("hall", rect(-9000, 0, 8, 8))]
    )
    def test_zones_have_to_be_in_their_area(self, part):
        [problem] = make(HALL, part, START).problems()

        assert problem.message == "is outside of 'hall'"


class TestTripwires:
    def test_only_one_line_has_the_action(self):
        wire = Tripwire("hall", (-200, -450), (-200, 450), action=Action("Exit_Normal"))
        built = make(HALL, wire, START).build()
        lines = [line for line in built.data.linedefs if line.special]
        corners = {
            (built.data.vertices[index].x, abs(built.data.vertices[index].y))
            for line in lines
            for index in (line.start_vertex, line.end_vertex)
        }

        assert len(lines) == 1
        assert corners == {(-200, 450)}
        assert built.plan.reachable("PLAYER1_START") >= {"hall"}

    @pytest.mark.parametrize("engine", Engine)
    def test_actions_can_be_for_the_area_behind(self, engine):
        lower = Action("Floor_LowerToLowest")
        wire = Tripwire("hall", (-200, -450), (-200, 450), action=lower)
        built = make(HALL, wire, START, engine=engine).build()

        assert sum(bool(line.special) for line in built.data.linedefs) == 1

    def test_the_line_has_an_id_and_fields(self):
        settings = {"line_id": "wire", "extra": {"blocksight": True}}
        glow = Action("Line_SetBlocking", id="wire", setflags=1)
        wire = Tripwire("hall", (-200, -450), (-200, 450), action=glow, **settings)
        built = make(HALL, wire, START).build()
        [line] = [line for line in built.data.linedefs if line.special]

        assert line.tag == line.args[0] > 0
        assert line.extra == {"blocksight": True}


class TestSpawnSpots:
    def test_ids_are_numbers_in_a_row(self):
        spots = SpawnSpots("hall", 12, tid="spots", kinds=("Cyberdemon",))
        other = Thing("MAP_SPOT", 0, 0, tid=250)
        built = make(HALL, START, other, spots).build()
        ids = [thing.tid for thing in built.data.things if thing.tid not in (0, 250)]

        assert ids == [*range(238, 250)]

    def test_what_appears_has_room(self):
        things = SpawnSpots("hall", 12, 1, ("Medikit", "Cyberdemon"))
        built = make(HALL, START, things).build()
        spots = [Point(thing.x, thing.y) for thing in built.data.things if thing.tid]

        assert all(HALL.outline.exterior.distance(spot) >= 40 for spot in spots)

    def test_unknown_things_cannot_appear(self):
        [problem] = make(HALL, START, SpawnSpots("hall", 1, 1, ("Medkit",))).problems()

        assert "Medikit" in problem.hint

    def test_scripts_know_the_ids(self):
        site = make(HALL, START, SpawnSpots("hall", 12, tid="spots"))._site

        assert site.numbers["TID"].constants == {
            "TID_SPOTS": 244,
            "TID_SPOTS_COUNT": 12,
        }

    def test_other_things_keep_clear(self):
        spots = SpawnSpots("hall", 6, tid=6000)
        built = make(HALL, START, spots, ScatteredThings("MEDIKIT", "hall", 6)).build()
        places = {(thing.x, thing.y) for thing in built.data.things}

        assert built.plan.region("hall").area > 0
        assert len(places) == 13

    def test_missing_spots_are_an_error(self):
        closet = Area("closet", rect(0, 0, 100, 100))
        parts = closet, Thing("PLAYER1_START", 0, 0), SpawnSpots("closet", 9, tid=1)

        [problem] = Map(parts).problems()
        assert problem.is_error
        assert "found room for only" in problem.message

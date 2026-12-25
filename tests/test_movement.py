"""Finding out whether players can finish a map, and what stops them."""

from __future__ import annotations

from dataclasses import replace

import pytest

from doomgen import (
    Action,
    Area,
    Damage,
    Door,
    Exit,
    Map,
    MovingWall,
    Opening,
    Script,
    Switch,
    Teleporter,
    Thing,
    Trigger,
    Void,
    rect,
)

ROOM = Area("room", rect(0, 0, 512, 512))
LEDGE = Area("ledge", rect(512, 0, 512, 512), 200, 400, tag="ledge")
START = Thing("PLAYER1_START", -100, 0)
STEP = Opening("room", "ledge")
FAR = Exit("ledge", near=(600, 100))
LOST = "Exit ledge-exit: players cannot get there"


def find(*parts) -> list[str]:
    """The problems of a map with a high ledge, without their hints."""
    found = Map((START, FAR, *parts)).problems()
    return [f"{problem.part}: {problem.message}" for problem in found]


@pytest.fixture
def switch():
    return lambda name, **options: Switch("room", action=Action(name, **options))


class TestActions:
    TOO_HIGH = "Opening room-ledge opening: a step of {} units is too high to climb"

    def test_switches_bring_floors_into_reach(self, switch):
        lowers = switch("Floor_LowerToLowest", tag="ledge")

        assert not find(ROOM, LEDGE, STEP, lowers)

    @pytest.mark.parametrize(
        "name, options, step",
        [
            ("Floor_LowerByValue", {"height": 8}, 192),
            ("Floor_RaiseByValue", {"height": 200}, 200),
            ("Light_ChangeToValue", {"value": 0}, 200),
        ],
    )
    def test_a_switch_alone_is_not_enough(self, switch, name, options, step):
        found = find(ROOM, LEDGE, STEP, switch(name, tag="ledge", **options))

        assert self.TOO_HIGH.format(step) in found
        assert LOST in found

    def test_small_moves_add_up(self, switch):
        lowers = switch("Floor_LowerByValue", tag="ledge", height=8)
        again = replace(lowers, trigger=Trigger(repeats=True))

        assert not find(ROOM, LEDGE, STEP, again)

    def test_doors_need_an_action_that_opens_them(self):
        light = Action("Light_ChangeToValue", tag=0, value=0)
        low = replace(LEDGE, floor=0)

        assert not find(ROOM, low, Door("room", "ledge"))
        assert "Door room-ledge: too low for a player" in find(
            ROOM, low, Door("room", "ledge", action=light)
        )

    @pytest.mark.parametrize("code, is_moved", [("TAG_LEDGE", True), ("7", False)])
    def test_scripts_move_the_areas_that_they_name(self, code, is_moved):
        script = Script("OPEN", f"Floor_LowerToLowest({code}, 32);")

        assert (LOST in find(ROOM, LEDGE, STEP, script)) != is_moved


class TestSpace:
    """Areas can have several pieces that players cannot walk between."""

    LOW = replace(LEDGE, floor=0)
    CUT = Void(rect(0, 0, 40, 600))

    def test_walls_can_cut_an_area_in_two(self):
        assert not find(ROOM, self.LOW, STEP)
        assert LOST in find(ROOM, self.LOW, STEP, self.CUT)

    def test_keys_can_be_on_the_far_side(self):
        parts = ROOM, self.LOW, Door("room", "ledge", lock="RED")
        key = Thing("RED_KEYCARD", 100, 0)

        assert not find(*parts, key)
        assert LOST in find(*parts, key, self.CUT)

    def test_walls_block_the_way_unless_something_moves_them(self, switch):
        wall = MovingWall("wall", rect(200, 0, 32, 512))
        opens = switch("Polyobj_Move", po="wall")

        assert LOST in find(ROOM, self.LOW, STEP, wall)
        assert not find(ROOM, self.LOW, STEP, wall, opens)


class TestTraps:
    PIT = Area("pit", rect(0, -512, 512, 512), -200)
    EDGE = Opening("room", "pit")
    PARTS = ROOM, replace(LEDGE, floor=0), STEP, PIT, EDGE

    def test_players_need_a_way_out(self):
        way_out = Teleporter("pit", "room", (0, -500), (0, 100))

        assert find(*self.PARTS) == [
            "Area pit: players cannot get from here to an exit"
        ]
        assert not find(*self.PARTS, way_out)

    def test_deadly_floors_are_meant_to_end_the_game(self):
        *parts, pit, edge = self.PARTS

        assert not find(*parts, replace(pit, damage=Damage(20)), edge)

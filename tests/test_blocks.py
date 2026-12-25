"""Blocks that move sideways or turn."""

from __future__ import annotations

from doomgen import HEXEN, MovingWall, SwingingDoor, rect
from doomgen.engine import ACTIONS, THINGS
from tests.test_map import DEPOT, HALL, START, make

WALL = MovingWall("gate", rect(-300, 0, 32, 128), when_blocked="PolySpawnCrush")


def test_walls_wait_outside_of_the_map():
    built = make(HALL, WALL, START).build()
    data = built.data
    kinds = {thing.type: thing for thing in data.things}
    anchor, marker = kinds[THINGS["PolyAnchor"]], kinds[THINGS["PolySpawnCrush"]]
    [first] = [
        line
        for line in data.linedefs
        if line.special == ACTIONS["Polyobj_StartLine"].number
    ]

    assert data.format == HEXEN
    assert (marker.x, marker.y) == (-300, 0)
    assert anchor.x > 100
    assert first.args[0] == anchor.angle == marker.angle


def test_other_things_keep_clear():
    wall = MovingWall("gate", HALL.outline.buffer(-10))
    plan = make(HALL, wall, START).plan()

    assert plan.spots("hall", 3) == []


def test_walls_need_an_area():
    wall = MovingWall("gate", rect(900, 900, 32, 32))
    [problem] = make(HALL, wall, START).problems()

    assert problem.message == "is not in any area"


def test_swinging_doors_lead_somewhere():
    door = SwingingDoor("hall", "depot", width=64)
    built = make(HALL, DEPOT, door, START).build()

    assert "depot" in built.plan.reachable("PLAYER1_START")
    swings = [
        line
        for line in built.data.linedefs
        if line.special == ACTIONS["Polyobj_DoorSwing"].number
    ]
    assert len(swings) == 3

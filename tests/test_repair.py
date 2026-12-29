"""Parts that do not work get replaced by similar ones."""

from __future__ import annotations

from dataclasses import replace

import pytest
from shapely.geometry import box

from doomgen import (
    Area,
    Columns,
    Corridor,
    Door,
    Exit,
    Lift,
    Map,
    Obstacles,
    Opening,
    Stairs,
    Thing,
    Void,
    repair,
)
from doomgen.map.repair import _count
from tests.test_map import DEPOT, HALL, START, VAULT, make

WAY = Opening("hall", "depot")


def kinds(repaired: Map) -> list[type]:
    return [type(part) for part in repaired.parts]


def test_a_good_map_stays_the_same():
    good = make(HALL, DEPOT, WAY, START)

    assert repair(good) is good


def test_removing_an_error_is_worth_two_warnings():
    broken = HALL, START, Thing("UNICORN", 0, 0)
    errors = make(*broken, Door("hall", "attic"))
    warnings = make(*broken, Thing("IMP", -1000, 0), Thing("DEMON", -1200, 0))

    assert _count(make(*broken)) < _count(warnings) < _count(errors)


def test_corridors_get_another_width():
    rocks = Void(box(-1200, 450, -48, 675)), Void(box(48, 450, 1200, 675))
    broken = make(HALL, VAULT, *rocks, Corridor("hall", "vault", 128), START)

    repaired = repair(broken)

    assert broken.errors() and not repaired.errors()
    [corridor] = [part for part in repaired.parts if isinstance(part, Corridor)]
    assert corridor.width == 96


def test_short_stairs_become_a_lift():
    attic = Area("attic", box(-250, 500, 250, 900), floor=160, ceiling=400)
    broken = make(replace(HALL, ceiling=400), attic, Stairs("hall", "attic"), START)

    repaired = repair(broken)

    assert broken.errors() and not repaired.errors()
    assert Lift in kinds(repaired) and Stairs not in kinds(repaired)


def test_shortcuts_can_be_left_out():
    shortcut = Corridor("hall", "depot", name="shortcut")
    broken = make(HALL, DEPOT, WAY, shortcut, START)

    assert kinds(repair(broken)) == [Area, Area, Opening, Thing]


def test_a_shortcut_with_a_lift_is_better_than_none():
    attic = Area("attic", box(-250, 500, 250, 900), floor=160, ceiling=400)
    porch = Area("porch", box(-1200, 0, -800, 900), floor=160, ceiling=400)
    ways = Lift("hall", "porch"), Corridor("porch", "attic")
    hall = replace(HALL, ceiling=400)
    broken = make(hall, attic, porch, *ways, Stairs("hall", "attic"), START)

    repaired = repair(broken)

    assert broken.errors() and not repaired.errors()
    assert kinds(repaired).count(Lift) == 2


def test_doors_stay_at_the_passage_that_takes_the_place_of_stairs():
    attic = Area("attic", box(-250, 500, 250, 900), floor=160, ceiling=400)
    stairs, door = Stairs("hall", "attic", name="steps"), Door("hall", "steps/1")
    broken = make(replace(HALL, ceiling=400), attic, stairs, door, START)

    repaired = repair(broken)

    assert broken.errors() and not repaired.errors()
    assert [
        (one.start, one.end) for one in repaired.parts if isinstance(one, Door)
    ] == [("hall", "steps")]


def test_doors_go_with_their_shortcut():
    shortcut = Corridor("hall", "depot", name="shortcut")
    broken = make(HALL, DEPOT, WAY, shortcut, Door("shortcut", "depot"), START)

    assert kinds(repair(broken)) == [Area, Area, Opening, Thing]


@pytest.mark.parametrize(
    "corridor", [Corridor("attic", "hall"), Corridor("hall", "depot", 1)]
)
def test_passages_that_cannot_be_repaired_stay(corridor):
    broken = make(HALL, DEPOT, corridor, START)

    assert Corridor in kinds(repair(broken))


def test_the_only_way_stays():
    broken = make(HALL, VAULT, Opening("hall", "vault"), START)

    assert Opening in kinds(repair(broken))


@pytest.mark.parametrize(
    "part",
    [Columns("hall", margin=600), Exit("hall", at=(90, 0))],
)
def test_fixtures_move_and_details_are_left_out(part):
    broken = make(HALL, part, START)

    repaired = repair(broken)

    assert broken.errors() and not repaired.errors()
    assert (Exit in kinds(repaired)) == isinstance(part, Exit)


def test_obstacles_that_block_the_way_are_left_out():
    alley = Area("alley", box(0, 0, 900, 128))
    start = Thing("PLAYER1_START", 20, 64)
    broken = make(alley, Obstacles("alley", 6, spacing=8), start)

    assert broken.errors()
    assert kinds(repair(broken)) == [Area, Thing]


def test_errors_without_a_repair_stay():
    broken = make(HALL, Door("hall", "attic"), Thing("UNICORN", 0, 0), START)

    assert "Thing UNICORN" in str(repair(broken).errors()[0])

"""Parts that find a place in an area on their own."""

from __future__ import annotations

from dataclasses import replace
from itertools import combinations

import pytest
from shapely.geometry import Point, box

from doomgen import (
    Area,
    Exact,
    Map,
    Obstacles,
    Opening,
    ScatteredThings,
    SpawnSpots,
    Style,
    Thing,
    ThingType,
    Voronoi,
    rect,
)
from doomgen.engine.limits import PLAYER_RADIUS
from doomgen.storage import InvalidValue
from tests.test_map import DEPOT, HALL, START, make
from tests.test_problems import found

DEMONS = ScatteredThings("DEMON", "hall", 8)
FLOOR_LAMP = 2028
CRATES = Obstacles("hall", 6, height=48)


@pytest.mark.parametrize("style", [Exact(), Voronoi()])
@pytest.mark.parametrize("seed", range(3))
def test_nothing_overlaps(style, seed):
    room = make(HALL, CRATES, DEMONS, START, geometry=style, seed=seed)

    assert room.problems() == ()

    built = room.build()
    demons = [
        rect(thing.x, thing.y, 60, 60)
        for thing in built.data.things
        if thing.type == ThingType.DEMON
    ]
    hall = built.plan.region("hall")
    crates = [built.plan.region(f"hall-obstacle/{number}") for number in range(1, 7)]
    assert len(demons) == 8
    assert all(hall.buffer(0.5).covers(demon) for demon in demons)
    for first, second in combinations(crates, 2):
        assert first.distance(second) >= CRATES.spacing - 1.5


def test_the_seed_decides_the_places():
    def places(seed: int) -> list[tuple[float, float, int]]:
        things = make(HALL, DEMONS, START, seed=seed).build().data.things
        return [(thing.x, thing.y, thing.angle) for thing in things]

    assert places(1) == places(1)
    assert places(1) != places(2)


def test_scattered_parts_can_be_saved():
    room = make(HALL, replace(CRATES, style=Style("CRATOP2")), DEMONS, START)

    assert Map.from_json(room.to_json()) == room


def test_things_get_closer_if_there_is_no_room():
    closet = Area("closet", box(-800, -450, -640, -290))
    imps = ScatteredThings("IMP", "closet", 5, spacing=512)

    problems = found(closet, imps, replace(START, x=-660, y=-310), errors=False)

    assert problems == []


def test_spots_may_be_at_the_open_end_of_a_passage():
    porch = Area("porch", box(100, -32, 140, 32))
    imp = ScatteredThings("IMP", "porch")

    assert found(HALL, porch, Opening("hall", "porch"), imp, START, errors=False) == []
    assert found(HALL, porch, imp, START, errors=False) != []


@pytest.mark.parametrize("seed", range(3))
def test_things_can_be_near_another_one(seed):
    others = [
        ScatteredThings(
            f"PLAYER{number}_START", "hall", near="PLAYER1_START", distance=100
        )
        for number in (2, 3)
    ]
    first = ScatteredThings("PLAYER1_START", "hall")

    built = make(HALL, *others, first, seed=seed).build()

    start, *near = sorted(built.data.things, key=lambda thing: thing.type)
    assert len(near) == 2
    for thing in near:
        assert Point(thing.x, thing.y).distance(Point(start.x, start.y)) <= 101


def test_the_other_thing_has_to_exist():
    lonely = ScatteredThings("IMP", "hall", near="BARON")

    assert "there is no thing 'BARON'" in str(found(HALL, lonely, START))


def test_spots_that_are_used_one_at_a_time_need_little_room():
    closet = Area("closet", box(-800, -450, -736, -386))
    spots = SpawnSpots("closet", 5, "spots", ("IMP",))

    assert found(HALL, closet, spots, START) != []
    shared = [replace(spots, tid=tid, may_overlap=True) for tid in ("imps", "keys")]
    assert found(HALL, closet, *shared, START) == []


def test_a_given_angle_is_kept():
    built = make(HALL, replace(DEMONS, angle=90), START).build()

    assert {thing.angle for thing in built.data.things} == {90}


def test_what_does_not_fit_is_reported():
    crowd, maze = replace(DEMONS, count=500), replace(CRATES, count=100)

    first, second = found(HALL, crowd, maze, START, errors=False)

    assert first.startswith("Obstacles hall-obstacle: found room for only ")
    assert second.startswith("ScatteredThings DEMON in hall: found room for only ")


@pytest.mark.parametrize(
    "part, message",
    [
        (replace(DEMONS, area="hal"), "there is no area 'hal'"),
        (replace(CRATES, area="hal"), "there is no area 'hal'"),
        (replace(DEMONS, kind="UNICORN"), "unknown kind of thing 'UNICORN'"),
        (
            Obstacles("lane", 1, footprint=(90, 64), spacing=8),
            "no way to place them without blocking the area",
        ),
    ],
)
def test_impossible_parts(part, message):
    lane = Area("lane", box(200, -400, 300, 0))

    [problem] = found(HALL, lane, part, START)
    assert problem.endswith(f": {message}")


@pytest.mark.parametrize(
    "kinds, message",
    [
        ((), "kinds: needs at least one"),
        (("poly2",), r"kinds\[0\]: expected one of box"),
    ],
)
def test_impossible_kinds_of_obstacles(kinds, message):
    with pytest.raises(InvalidValue, match=message):
        Obstacles("hall", 3, kinds=kinds)


def test_an_unknown_start_of_the_walk_is_reported():
    problems = found(HALL, replace(DEMONS, far_from="hal"), START)

    assert problems == ["ScatteredThings DEMON in hall: unknown place 'hal'"]


@pytest.mark.parametrize("height, top", [(48, 48), (500, 128), (None, 128)])
def test_obstacles_end_at_the_ceiling(height, top):
    built = make(HALL, replace(CRATES, height=height), START).build()

    crate = built.sector("hall-obstacle/1")

    assert (crate.floor_height, crate.ceiling_height) == (top, 128)
    assert crate.floor_texture == built.sector("hall").floor_texture


def test_obstacles_stay_clear_of_things_with_a_fixed_place():
    guards = [Thing("IMP", x, y) for x in (-600, -350, -100) for y in (-250, 0, 250)]
    built = make(HALL, CRATES, *guards, replace(START, y=-125)).build()

    hall = built.plan.region("hall")

    for thing in built.data.things:
        distance = hall.boundary.distance(Point(thing.x, thing.y))
        assert distance >= PLAYER_RADIUS + CRATES.spacing / 2


def test_an_area_in_two_pieces_can_have_obstacles():
    river = Area("river", box(-400, -450, -300, 450), must_reach=False)

    assert found(HALL, river, CRATES, START) == []


def test_things_only_use_their_own_area():
    door = Opening("hall", "depot")
    built = make(HALL, DEPOT, door, START, replace(DEMONS, area="depot")).build()

    assert {built.plan.area_at(t.x, t.y) for t in built.data.things} == {
        "hall",
        "depot",
    }


def test_things_can_start_far_away():
    medikits = ScatteredThings("MEDIKIT", ("hall", "depot"), 5, far_from="hall")
    plan = make(
        HALL, DEPOT, Opening("hall", "depot"), START, replace(medikits, distance=400)
    ).plan()
    spots = [(t.x, t.y) for t in plan._site.things if t.number == 2012]

    assert len(spots) == 5
    assert all(plan.distance("hall", spot) >= 400 for spot in spots)


def test_things_stay_clear_of_walls_between_their_areas():
    twin = Area("twin", rect(100, 0, 200, 600)), Area("other", rect(300, 0, 200, 600))
    imps = ScatteredThings("IMP", ("twin", "other"), 12)
    start = replace(START, x=100, y=0)

    assert found(*twin, Opening("twin", "other"), imps, start, errors=False) == []


def test_too_long_walks_are_reported():
    [problem] = found(
        HALL, replace(DEMONS, far_from="hall", distance=9000), START, errors=False
    )

    assert problem.endswith("found room for only 0 of 8 at least 9000 from hall")


def test_things_can_stand_at_walls():
    lamps = ScatteredThings(FLOOR_LAMP, "hall", 6, at_walls=True)
    built = make(HALL, DEPOT, Opening("hall", "depot"), START, lamps).build()
    hall = built.plan.region("hall")
    distances = [
        hall.exterior.distance(Point(thing.x, thing.y))
        for thing in built.data.things
        if thing.type == FLOOR_LAMP
    ]

    assert len(distances) == 6
    assert max(distances) < 30

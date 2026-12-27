"""Rooms get something in their middle, and stay as easy to walk through."""

from __future__ import annotations

from dataclasses import replace

import pytest
from shapely.geometry import LineString

from doomgen import (
    BSP,
    Balcony,
    CellularAutomaton,
    Columns,
    Door,
    Exact,
    Exit,
    Inset,
    Map,
    Obstacles,
    Part,
    Prim,
    RoomDetails,
    Rooms,
    ScatteredThings,
    Style,
    Thing,
    Voronoi,
    Zone,
    rect,
)
from doomgen.defaults import CEILING_HEIGHT, DETAIL_MARGIN
from doomgen.engine.limits import PLAYER_RADIUS
from tests.test_map import DEPOT, HALL, START, make
from tests.test_problems import found


def test_an_inset_is_clear_of_the_walls():
    plan = make(HALL, Inset("hall", 16, 32), START).plan()

    stage, hall = plan.region("hall-inset"), plan.region("hall")
    assert stage.distance(hall.exterior) == DETAIL_MARGIN
    assert stage.union(hall).area == HALL.outline.area


def test_an_inset_moves_floor_and_ceiling():
    built = make(HALL, Inset("hall", -16, 32), START).build()

    pit = built.data.sectors[built.sector_indices["hall-inset"]]
    assert (pit.floor_height, pit.ceiling_height) == (-16, CEILING_HEIGHT + 32)


def test_columns_leave_room_to_walk():
    plan = make(HALL, Columns("hall"), START).plan()

    columns = [plan.region(f"hall-columns/{number}") for number in range(1, 5)]
    for number, column in enumerate(columns):
        gaps = [column.distance(other) for other in columns[:number]]
        assert min(gaps, default=100) >= 2 * PLAYER_RADIUS


def test_columns_keep_away_from_things():
    imp = Thing("IMP", HALL.outline.bounds[0] + 112, HALL.outline.bounds[1] + 112)

    plan = make(HALL, Columns("hall"), imp, START).plan()

    assert len([area for area in plan.areas if "columns" in area]) == 3


@pytest.mark.parametrize("kind", [Inset, Columns])
def test_too_small_rooms_are_reported(kind):
    big = kind("hall", margin=500, name="big")

    assert found(HALL, big, START) == [f"{kind.__name__} big: found no space"]


@pytest.mark.parametrize(
    "geometry, gap",
    [(Exact(), 0), (Exact(), 64), (Voronoi(), 0), (Voronoi(), 64)]
    + [(CellularAutomaton(), 64)],
)
def test_details_break_no_map(geometry, gap):
    level = Map(
        (
            RoomDetails(share=1),
            Rooms(
                rect(0, 0, 2400, 2400),
                BSP(8),
                links=Prim(),
                gap=gap,
                locks=("RED",),
                frames=0.5,
            ),
            ScatteredThings("PLAYER1_START", "room 0"),
            Exit("room 5"),
            ScatteredThings("IMP", "room", 8),
        ),
        geometry=geometry,
        seed=4,
    )

    assert level.problems() == ()
    assert [area for area in level.plan().areas if area.startswith("room 1-")]


def test_details_take_what_other_parts_leave():
    pad = Zone("hall", rect(-350, 0, 64, 64), name="pad")
    others: tuple[Part, ...] = (Exit("hall"), pad, Obstacles("hall", 2), START)

    alone = make(HALL, *others).plan()
    detailed = make(RoomDetails(share=1), HALL, *others)

    assert detailed.problems() == ()
    for area in ("pad", "hall-exit", "hall-obstacle/1"):
        assert detailed.plan().region(area).equals(alone.region(area))


def test_special_rooms_stay_as_they_are():
    lift = replace(HALL, tag="lift")

    assert make(lift, RoomDetails(share=1), START).plan().areas == ("hall",)


def test_the_columns_of_a_room_are_a_group():
    detailed = make(HALL, RoomDetails(share=1, kinds=("columns",)), START)

    pillars = [f"hall-columns/{number}" for number in range(1, 5)]
    assert detailed._site.groups == {"hall-columns": pillars}


def test_details_can_be_for_some_rooms():
    parts = HALL, DEPOT, Door("hall", "depot"), START
    details = RoomDetails(("depot",), share=1, kinds=("skylight",))

    plan = make(*parts, details).plan()

    assert "depot-skylight" in plan.areas
    assert not [area for area in plan.areas if area.startswith("hall-sky")]


def test_a_skylight_is_brighter():
    dark = replace(HALL, style=Style(light_level=100))
    details = RoomDetails(share=1, kinds=("skylight",))

    built = make(dark, details, START).build()

    light = built.data.sectors[built.sector_indices["hall-skylight"]]
    assert light.ceiling_texture == "F_SKY1"
    assert light.light_level > 100


@pytest.mark.parametrize("height, steps", [(24, 0), (48, 1), (72, 2)])
def test_balconies_have_the_steps_that_they_need(height, steps):
    level = make(replace(HALL, ceiling=192), Balcony("hall", height), START)

    names = {area for area in level.plan().areas if "balcony" in area}
    floors = [level._site.plan.config(name).floor for name in names]

    assert level.problems() == ()
    assert len(names) == steps + 1
    assert max(floors) == height


def test_balconies_leave_passages_free():
    door = Door("hall", "depot")

    for seed in range(8):
        level = make(HALL, DEPOT, door, Balcony("hall", 48), START, seed=seed)
        plan = level.plan()
        assert level.problems() == ()
        assert (
            plan.region("hall-balcony").distance(plan.region("hall-depot"))
            >= 2 * PLAYER_RADIUS
        )


def test_a_balcony_needs_headroom():
    assert found(HALL, Balcony("hall", 100), START) == [
        "Balcony hall-balcony: found no space"
    ]


def test_paths_do_not_touch_a_ledge():
    balcony = Balcony("hall", 48, near=(HALL.outline.bounds[0], 0))
    plan = make(HALL, balcony, START).plan()

    up = LineString(plan.path("hall", "hall-balcony"))
    down = plan.distance("hall-balcony", "hall")

    foot = up.intersection(plan.region("hall"))
    assert foot.distance(plan.region("hall-balcony")) >= PLAYER_RADIUS - 1
    assert down < up.length

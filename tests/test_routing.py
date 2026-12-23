"""Ways for corridors around other areas."""

from __future__ import annotations

from functools import partial

import pytest
from shapely.affinity import rotate
from shapely.geometry import Polygon

from doomgen import as_polygon, rect
from doomgen.geometry.routing import route_corridor


def make_room(x: float, y: float, size: float = 300) -> Polygon:
    return as_polygon(rect(x, y, size, size))


def test_aligned_rooms_get_a_straight_corridor():
    west, east = make_room(-600, 0, 400), make_room(600, 0, 400)

    route = route_corridor(west, east, 128)

    between = route.polygon.difference(west.union(east))
    assert route.kind == "straight"
    assert between.bounds == pytest.approx((-400, -64, 400, 64))


def test_diagonal_rooms_get_one_bend():
    first, second = make_room(-800, -800), make_room(800, 800)

    route = route_corridor(first, second, 128)

    assert route.kind == "L"
    for room in (first, second):
        door = route.polygon.difference(room).buffer(0.5).intersection(room.boundary)
        assert door.length >= 128


def test_slanted_walls_get_a_corridor_that_meets_them_head_on():
    turned = partial(rotate, angle=30, origin=(0, 0))
    west, east = turned(make_room(-400, 0)), turned(make_room(400, 0))
    others = turned(make_room(0, 400, 600)).union(turned(make_room(0, -400, 600)))

    route = route_corridor(west, east, 128, lambda _: others)

    assert route.kind == "slanted"
    assert route.centerline.length == pytest.approx(800, abs=2)


def test_corridors_go_around_other_areas():
    tower = as_polygon(rect(0, 0, 300, 1400))

    route = route_corridor(make_room(-800, 0), make_room(800, 0), 128, lambda _: tower)

    assert route.kind == "grid"
    assert route.polygon.intersection(tower).area < 1


def test_surrounded_rooms_have_no_way_out():
    moat = make_room(0, 0, 1000).difference(make_room(0, 0, 400))
    bounds = (-500, -500, 500, 500)

    rooms = make_room(0, 0, 200), make_room(1000, 0, 200)

    assert route_corridor(*rooms, 128, lambda _: moat, bounds) is None

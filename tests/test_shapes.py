"""Polygons to make areas from."""

from __future__ import annotations

import pytest
from shapely.geometry import Point

from doomgen import as_polygon, circle, next_to, rect, regular_polygon, ring


def test_four_numbers_are_a_rectangle_around_a_center():
    assert as_polygon((0, 0, 100, 50)).bounds == (-50, -25, 50, 25)


@pytest.mark.parametrize(
    "side, bounds",
    [
        ("left", (-154, 20, -54, 60)),
        ("right", (54, 20, 154, 60)),
        ("above", (-40, 104, 60, 144)),
        ("below", (-40, -144, 60, -104)),
    ],
)
def test_rectangles_can_be_next_to_another_shape(side, bounds):
    room = rect(0, 0, 100, 200)
    shift = 40 if side in ("left", "right") else 10

    assert next_to(room, side, 100, 40, gap=4, shift=shift).bounds == bounds


def test_circles_have_walls_of_a_fair_length():
    corners = circle(0, 0, 64).exterior.coords

    assert Point(corners[0]).distance(Point(corners[1])) >= 15
    assert len(circle(0, 0, 256, segments=32).exterior.coords) == 33


def test_rings_have_a_hole():
    band = ring(0, 0, 100, 200, segments=24)

    assert band.contains(Point(150, 0)) and not band.contains(Point(0, 0))


def test_corners_are_moved_to_map_units():
    shape = as_polygon(circle(0.3, 0.2, 100, segments=16))

    assert all(x == int(x) and y == int(y) for x, y in shape.exterior.coords)


@pytest.mark.parametrize("sides", [3, 6])
def test_regular_polygons(sides):
    assert len(regular_polygon(0, 0, 100, sides).exterior.coords) == sides + 1


def test_rectangles_keep_their_size():
    assert rect(10, 20, 30, 40).area == 1200

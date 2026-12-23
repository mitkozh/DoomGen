"""Polygon engine: exact outlines, routes around other areas, rectangular doors."""

from __future__ import annotations

import pytest
from shapely.geometry import LineString, Point, box

from doomgen.geometry import PolygonGeometry, PolygonLayout
from doomgen.geometry.polygon import door_strip


@pytest.fixture
def geometry() -> PolygonGeometry:
    return PolygonGeometry()


def make_layout(**outlines) -> PolygonLayout:
    layout = PolygonLayout()
    for name, outline in outlines.items():
        layout.add(name, outline)
    return layout


def test_fit_keeps_the_outline(geometry):
    outline = box(-100, -50, 100, 50)

    assert geometry.fit(outline).equals(outline)


def test_route_joins_both_areas_and_avoids_others(geometry):
    layout = make_layout(
        a=box(-800, -200, -400, 200),
        b=box(400, -200, 800, 200),
        pillar=box(-100, -250, 100, 250),
    )

    route = geometry.route(layout, "a", "b", 128)

    assert route.polygon.intersects(layout.region("a"))
    assert route.polygon.intersects(layout.region("b"))
    assert route.polygon.intersection(layout.region("pillar")).area == 0


def test_route_is_none_when_bounds_leave_no_way_through():
    geometry = PolygonGeometry(bounds=(-500, -200, 500, 200))
    layout = make_layout(
        a=box(-500, -200, -300, 200),
        b=box(300, -200, 500, 200),
        wall=box(-50, -200, 50, 200),
    )

    assert geometry.route(layout, "a", "b", 128) is None


def test_doorway_is_centred_on_the_shared_wall(geometry):
    layout = make_layout(a=box(-300, -200, 0, 200), b=box(0, -100, 300, 300))

    door = geometry.doorway(layout, "a", "b", 96)

    assert door.equals(box(-8, 2, 8, 98))


def test_door_strip_has_the_given_depth():
    assert door_strip(LineString([(0, 0), (0, 200)]), 96, 32).equals(
        box(-16, 52, 16, 148)
    )


def test_doorway_shrinks_to_a_short_wall(geometry):
    layout = make_layout(a=box(-300, -200, 0, 200), b=box(0, 0, 300, 40))

    assert geometry.doorway(layout, "a", "b", 128).bounds == (-8, 0, 8, 40)


def test_doorway_uses_the_longest_straight_piece(geometry):
    notched = box(0, -200, 300, 200).difference(box(0, 100, 50, 200))
    layout = make_layout(b=notched, a=box(-300, -200, 100, 200))

    assert geometry.doorway(layout, "a", "b", 64).centroid.distance(Point(0, -50)) < 1


def test_doorway_is_none_for_separate_areas(geometry):
    layout = make_layout(a=box(-300, 0, -100, 100), b=box(100, 0, 300, 100))

    assert geometry.doorway(layout, "a", "b", 128) is None

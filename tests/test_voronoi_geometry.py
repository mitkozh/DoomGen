"""Voronoi engine: seeded organic outlines, winding routes, doors made of cells."""

from __future__ import annotations

import pytest
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from doomgen.engine.limits import PLAYER_RADIUS
from doomgen.geometry import PolygonLayout, VoronoiGeometry
from doomgen.geometry.free_space import free_space
from doomgen.geometry.stairs import slice_route

BOUNDS = (-1000, -1000, 1000, 1000)
PLAYER_WIDTH = 2 * PLAYER_RADIUS


def make_layout(geometry: VoronoiGeometry, **outlines) -> PolygonLayout:
    layout = PolygonLayout(BOUNDS)
    for name, outline in outlines.items():
        layout.add(name, geometry.fit(outline))
    return layout


@pytest.fixture(params=range(5))
def geometry(request) -> VoronoiGeometry:
    return VoronoiGeometry(BOUNDS, cells=400, seed=request.param)


def test_fit_follows_the_outline_with_irregular_walls(geometry):
    outline = box(-400, -400, 400, 400)

    region = geometry.fit(outline)

    assert region.symmetric_difference(outline).area < 0.25 * outline.area
    assert len(region.exterior.coords) > 20


def test_same_seed_repeats_and_other_seeds_differ():
    outline = box(-400, -400, 400, 400)
    first, repeat, other = (
        VoronoiGeometry(BOUNDS, cells=400, seed=seed).fit(outline) for seed in (1, 1, 2)
    )

    assert first == repeat
    assert not first.equals(other)


def test_outline_smaller_than_a_cell_still_gets_space(geometry):
    assert geometry.fit(box(10, 10, 14, 14)).area > 0


def test_neighbouring_areas_share_a_wall_without_overlap(geometry):
    left = geometry.fit(box(-400, -300, 0, 300))
    right = geometry.fit(box(0, -300, 400, 300))

    assert left.intersection(right).area == 0
    assert left.intersection(right).length > 400


@pytest.mark.parametrize("gap", [16, 64])
def test_areas_with_space_between_them_stay_apart(geometry, gap):
    left, right = box(-400, -300, 0, 300), box(gap, -300, 400, 300)

    first = geometry.fit(left, (), (left, right))
    second = geometry.fit(right, (), (first, right))

    assert first.distance(second) > gap / 5


def test_a_pointed_neighbour_takes_no_space_from_an_area(geometry):
    outline = box(0, -200, 400, 200)
    pointed = Polygon([(-500, -100), (-50, 0), (-500, 100)])

    alone = geometry.fit(outline)
    beside = geometry.fit(outline, (), (outline, pointed))

    assert beside.intersection(outline).equals(alone.intersection(outline))


def test_route_is_one_piece_wide_enough_at_both_ends(geometry):
    layout = make_layout(
        geometry,
        a=box(-900, -300, -500, 300),
        b=box(500, -300, 900, 300),
        pillar=box(-100, -400, 100, 400),
    )

    route = geometry.route(layout, "a", "b", 96)
    layout.add("corridor", route.polygon)

    assert layout.region("corridor").geom_type == "Polygon"
    assert route.polygon.intersection(layout.region("pillar")).area <= 1
    for room in ("a", "b"):
        assert layout.shared_boundary("corridor", room).length > PLAYER_WIDTH


def test_route_is_none_when_blocked(geometry):
    layout = make_layout(
        geometry,
        a=box(-900, -300, -500, 300),
        b=box(500, -300, 900, 300),
        wall=box(-100, -1000, 100, 1000),
    )

    assert geometry.route(layout, "a", "b", 96) is None


@pytest.mark.parametrize("width", [48, 128])
def test_doorway_opens_into_both_areas(geometry, width):
    layout = make_layout(geometry, a=box(-400, -300, 0, 300), b=box(0, -300, 400, 300))

    layout.add("door", geometry.doorway(layout, "a", "b", width), "overwrite")

    for room in ("a", "b"):
        assert layout.shared_boundary("door", room).length > PLAYER_WIDTH


def test_a_door_leaves_space_in_a_short_corridor(geometry):
    layout = make_layout(
        geometry, a=box(-400, -200, 0, 200), b=box(128, -200, 500, 200)
    )
    layout.add("corridor", geometry.route(layout, "a", "b", 96).polygon, "claim_void")

    layout.add("door", geometry.doorway(layout, "corridor", "b", 96), "overwrite")

    for name in ("corridor", "b"):
        assert not free_space(layout.region(name), PLAYER_RADIUS).is_empty


def test_doorway_is_none_for_separate_areas(geometry):
    layout = make_layout(geometry, a=box(-900, 0, -500, 300), b=box(500, 0, 900, 300))

    assert geometry.doorway(layout, "a", "b", 96) is None


def test_stair_slices_cover_the_whole_corridor(geometry):
    layout = make_layout(
        geometry, start=box(-800, -300, -400, 300), end=box(400, -300, 800, 300)
    )
    route = geometry.route(layout, "start", "end", 128)

    rooms = [layout.region("start"), layout.region("end")]
    steps = slice_route(route, rooms[0], 4, rooms[1])

    assert len(steps) == 4
    assert route.polygon.difference(unary_union([*steps, *rooms])).area < 5

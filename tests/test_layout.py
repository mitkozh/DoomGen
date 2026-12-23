"""How areas share the space of a map."""

from __future__ import annotations

import itertools

import numpy as np
import pytest
import shapely
from shapely.geometry import MultiPolygon, Point

from doomgen import rect, regular_polygon
from doomgen.engine.limits import MAX_LINE_LENGTH
from doomgen.geometry.arrangement import Edge
from doomgen.geometry.layout import PolygonLayout


def make_layout(**shapes) -> PolygonLayout:
    layout = PolygonLayout()
    for name, shape in shapes.items():
        layout.add(name, shape)
    return layout


def right_of(edge: Edge) -> Point:
    (x1, y1), (x2, y2) = edge.line.coords
    return Point((x1 + x2 + (y2 - y1) / 50) / 2, (y1 + y2 - (x2 - x1) / 50) / 2)


def test_the_front_of_every_wall_faces_its_area():
    layout = make_layout(west=rect(-100, 0, 200, 200), east=rect(100, 0, 200, 200))

    edges = layout.edges()

    assert len(edges) == 7
    assert [{edge.front, edge.back} for edge in edges if edge.back] == [
        {"west", "east"}
    ]
    assert all(layout.region(edge.front).contains(right_of(edge)) for edge in edges)


def test_areas_only_claim_free_space():
    layout = make_layout(first=rect(0, 0, 200, 200), second=rect(100, 0, 200, 200))

    assert layout.region("first").area == 200 * 200
    assert layout.region("second").area == 100 * 200


def test_lines_between_whole_corners_never_cross():
    shapes = [regular_polygon(7 * number, 5 * number, 90, 7) for number in range(12)]
    layout = make_layout(**{str(number): shape for number, shape in enumerate(shapes)})

    lines = [edge.line for edge in layout.edges()]

    corners = shapely.get_coordinates(lines)
    assert (corners == corners.round()).all()
    assert not shapely.STRtree(lines).query(lines, predicate="crosses").size


def test_an_area_without_free_space_is_empty():
    layout = make_layout(whole=rect(0, 0, 400, 400), inside=rect(0, 0, 100, 100))

    assert layout.region("inside").is_empty


def test_overwriting_cuts_an_area_in_pieces():
    layout = make_layout(room=rect(0, 0, 600, 200))
    layout.add("wall", rect(0, 0, 32, 200), mode="overwrite")

    assert len(layout.region("room").geoms) == 2


def test_areas_can_have_separate_pieces():
    pieces = MultiPolygon([rect(-200, 0, 100, 100), rect(200, 0, 100, 100)])
    layout = make_layout(pieces=pieces, between=rect(0, 0, 300, 100))

    assert layout.region("pieces").equals(pieces)
    assert layout.shared_boundary("pieces", "between").length == 200


def test_voids_belong_to_no_area():
    layout = make_layout(room=rect(0, 0, 400, 400))
    layout.set_void(rect(0, 0, 100, 100))

    assert layout.region("room").area == 400 * 400 - 100 * 100
    assert layout.area_at(0, 0) is None


def test_neighbours_do_not_split_the_other_walls():
    layout = make_layout(
        long=rect(0, 0, 1000, 200),
        first=rect(0, 200, 200, 200),
        second=rect(-400, 200, 200, 200),
    )

    bottom = [edge for edge in layout.edges() if edge.line.bounds[3] == -100]
    assert [edge.line.length for edge in bottom] == [1000]


def test_very_long_walls_are_split():
    edges = make_layout(sea=rect(0, 0, 40000, 512)).edges()

    assert max(edge.line.length for edge in edges) <= MAX_LINE_LENGTH


def add_shapes(layout: PolygonLayout, seed: int, count: int) -> None:
    rng = np.random.default_rng(seed)
    for number in range(count):
        x, y, size, turn = rng.uniform((-2000, -2000, 80, 0), (2000, 2000, 400, 90))
        corners = int(rng.integers(3, 9))
        name = None if number % 9 == 8 else f"a{number % 29}"
        mode = "overwrite" if name is None or rng.random() < 0.5 else "claim_void"
        layout.add(name, regular_polygon(x, y, size, corners, turn), mode)


@pytest.mark.parametrize("seed", range(6))
def test_answers_about_an_area_are_those_of_the_whole_map(seed):
    layout = PolygonLayout()
    for part in range(4):
        add_shapes(layout, 10 * seed + part, 30)
        whole = PolygonLayout()
        for shape in layout.shapes:
            whole.add(shape.area_id, shape.polygon, shape.mode)
        regions, pairs = whole.regions(), whole.touching_pairs()

        for name in sorted(regions):
            assert layout.region(name).equals(regions[name])
        for pair in itertools.combinations(sorted(regions), 2):
            assert layout.are_touching(*pair) == (pair in pairs)
        near = rect(0, 0, 500, 500)
        taken = whole.occupied(("a1",)).intersection(near)
        assert layout.occupied(("a1",), near).intersection(near).equals(taken)

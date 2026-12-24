"""Random spots and obstacles."""

from __future__ import annotations

from itertools import combinations

import numpy as np
import pytest
from shapely.geometry import Point

from doomgen import as_polygon, circle, rect, regular_polygon
from doomgen.algorithms.randomness import stable_rng
from doomgen.geometry.free_space import free_space
from doomgen.placement.obstacles import (
    ObstaclePlacementError,
    ObstacleScatter,
    make_footprint,
)
from doomgen.placement.spots import random_spots, relaxed_spots
from tests.helpers import smallest_distance

HALL = as_polygon(rect(0, 0, 1024, 1024))
PILLAR = as_polygon(circle(0, 0, 128))


@pytest.fixture
def rng() -> np.random.Generator:
    return np.random.default_rng(7)


def test_even_spots_fill_the_room(rng):
    spots = relaxed_spots(HALL, spacing=128, rng=rng)

    assert len(spots) == round(free_space(HALL, 16).area / 128**2)
    assert smallest_distance(spots) > 0.6 * 128


@pytest.mark.parametrize("count, spacing", [(12, 200), (60, 200)])
def test_random_spots_leave_room_around_things(rng, count, spacing):
    spots = random_spots(
        free_space(HALL, 20, [PILLAR]), count, spacing=spacing, clearance=20, rng=rng
    )

    assert len(spots) == count
    assert all(HALL.boundary.distance(Point(spot)) >= 20 for spot in spots)
    assert all(PILLAR.distance(Point(spot)) >= 20 for spot in spots)
    assert all(
        max(abs(a - c), abs(b - d)) >= 40 for (a, b), (c, d) in combinations(spots, 2)
    )


def test_random_spots_keep_their_spacing_if_there_is_room(rng):
    spots = random_spots(HALL, 12, spacing=200, clearance=20, rng=rng)

    assert smallest_distance(spots) >= 200


def test_things_touch_slanted_walls_with_their_corners():
    diamond = as_polygon(regular_polygon(0, 0, 100, 4))

    assert free_space(diamond, 16).bounds == pytest.approx((-68, -68, 68, 68))


def test_a_full_room_has_no_spots(rng):
    def find(clearance: float) -> list:
        free = free_space(PILLAR, clearance)
        return random_spots(free, 500, spacing=0, clearance=clearance, rng=rng)

    assert 0 < len(find(16)) < 500
    assert find(128) == []


def test_random_numbers_depend_on_the_seed_and_the_key():
    draws = {
        tuple(stable_rng(seed, "spots", area).integers(1000, size=4))
        for seed in (1, 2)
        for area in ("hall", "yard")
        for _ in range(2)
    }

    assert len(draws) == 4


def test_obstacles_can_be_walked_around(rng):
    keep_clear = [(-300, -300), (300, 300)]
    scatter = ObstacleScatter(
        (96, 96), ("box", "corner", "cross", "circle", "poly5"), 64, rotate=True
    )

    obstacles = scatter.place(HALL, 12, rng, keep_clear)

    assert len(obstacles) >= 10
    for first, second in combinations([*obstacles, HALL.boundary], 2):
        assert first.distance(second) >= 64 - 1.5
    for obstacle in obstacles:
        assert HALL.contains(obstacle)
        assert all(obstacle.distance(Point(point)) >= 16 for point in keep_clear)
    assert free_space(HALL, 16, obstacles).geom_type == "Polygon"


def test_obstacles_that_always_block_the_way_are_an_error(rng):
    lane = as_polygon(rect(0, 0, 100, 600))

    with pytest.raises(ObstaclePlacementError, match="always block a way"):
        ObstacleScatter((90, 64), spacing=8).place(lane, 1, rng)


def test_unknown_kinds_of_obstacles_are_rejected():
    with pytest.raises(ValueError, match="unknown kind of obstacle: 'crate'"):
        make_footprint("crate", (0, 0), (64, 64))

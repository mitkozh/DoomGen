"""Looking for a map that follows rules."""

from __future__ import annotations

import pytest

from doomgen import Map, Maze, ScatteredThings, first_valid


def make_maze(seed: int) -> Map:
    return Map((Maze(4, 4), ScatteredThings("PLAYER1_START", "room 0 0")), seed=seed)


def is_long(plan) -> bool:
    return plan.distance("room 0 0", "room 3 3") > 1500


def test_the_first_map_that_follows_the_rules_is_taken():
    found = first_valid(make_maze, range(100), [is_long])

    assert is_long(found.plan())
    assert not any(is_long(make_maze(seed).plan()) for seed in range(found.seed))


def test_maps_with_errors_are_skipped():
    def make(seed: int) -> Map:
        parts = make_maze(seed).parts
        return Map(parts if seed == 2 else parts[:1], seed=seed)

    assert first_valid(make, range(5)).seed == 2


def test_no_map_is_an_error():
    with pytest.raises(ValueError, match="no seed gives a map"):
        first_valid(make_maze, range(3), [lambda plan: False])

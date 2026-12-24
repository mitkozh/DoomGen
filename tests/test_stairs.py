"""Stairs have as many steps as fit, and players can climb them."""

from __future__ import annotations

import itertools

import pytest

from doomgen import Area, Map, Stairs, Thing, rect
from doomgen.engine.limits import MAX_STEP_HEIGHT


def climb(low, high, height: int, others=(), **settings) -> Map:
    x, y, *_ = low
    return Map(
        (
            Area("low", rect(*low)),
            Area("high", rect(*high), height, height + 128),
            *(
                Area(f"other {n}", rect(*shape), must_reach=False)
                for n, shape in enumerate(others)
            ),
            Stairs("low", "high", name="stairs", **settings),
            Thing("PLAYER1_START", x, y),
        )
    )


def floors(map: Map) -> list[int]:
    """Heights on the way up."""
    built = map.build()
    names = [name for name in built.sector_indices if name.startswith("stairs/")]
    return [built.sector(name).floor_height for name in ("low", *names, "high")]


def test_steps_lie_in_order_along_the_way():
    plan = climb((-800, 0, 400, 400), (800, 0, 400, 400), 96).plan()

    names = ["low", *(f"stairs/{number}" for number in range(1, 5)), "high"]
    assert all(plan.touch(*pair) for pair in itertools.pairwise(names))
    assert plan.region("stairs/1").bounds[0] == -600


def test_short_stairs_have_fewer_steps():
    [problem] = climb((-64, 0, 128, 128), (66, 0, 128, 128), 48).problems()

    assert problem.message == "only 2 of 4 steps fit"


@pytest.mark.filterwarnings("ignore:.*steps fit")
@pytest.mark.parametrize(
    "low, high, height, others, steps, width",
    [
        ((0, 0, 128, 128), (160, 100, 128, 128), 48, (), 4, 40),
        ((0, 0, 128, 128), (300, 150, 128, 128), 192, (), 10, 40),
        ((0, 0, 128, 128), (350, 375, 128, 128), 480, (), 22, 40),
        ((0, 0, 400, 400), (900, 300, 400, 400), 600, ((500, 400, 80, 600),), 160, 64),
    ],
    ids=["next to each other", "one bend", "steep", "around a corner"],
)
def test_bent_stairs_can_be_climbed(low, high, height, others, steps, width):
    stairs = climb(low, high, height, others, steps=steps, width=width)

    rises = [end - start for start, end in itertools.pairwise(floors(stairs))]

    assert max(rises) <= MAX_STEP_HEIGHT
    assert "high" in stairs.plan().reachable("low")


@pytest.mark.parametrize(
    "low, others",
    [((0, 0, 128, 128), ((45, 0, 16, 100),)), ((0, 0, 8, 128), ())],
    ids=["blocked exit", "narrow room"],
)
def test_stairs_without_a_landing_are_an_error(low, others):
    stairs = climb(low, (300, 0, 128, 128), 64, others, width=40)

    assert "no room for steps" in [problem.message for problem in stairs.problems()]

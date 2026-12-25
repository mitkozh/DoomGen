"""Areas whose space is only partly open, such as caves."""

from __future__ import annotations

import pytest
from shapely.geometry import Polygon

from doomgen import (
    Area,
    CellularAutomaton,
    Corridor,
    DiamondSquare,
    DiffusionLimitedAggregation,
    DrunkardsWalk,
    LSystem,
    Map,
    MidpointDisplacement,
    NoiseThreshold,
    Obstacles,
    Opening,
    Reaches,
    ScatteredThings,
    SimplexNoise,
    Thing,
    Void,
    WorleyNoise,
    next_to,
    rect,
)
from doomgen.storage import InvalidValue

STYLES = {
    "cellular automaton": CellularAutomaton(),
    "pillars": CellularAutomaton(0.4, 4, 3),
    "drunkard's walk": DrunkardsWalk(),
    "aggregation": DiffusionLimitedAggregation(),
    "perlin": NoiseThreshold(openness=0.4),
    "simplex": NoiseThreshold(SimplexNoise(), 0.4),
    "worley": NoiseThreshold(WorleyNoise(), 0.4),
    "diamond-square": NoiseThreshold(DiamondSquare(), 0.4),
    "midpoints": MidpointDisplacement(100),
    "plant": LSystem(),
    "dragon": LSystem("F", {"F": ("F+G",), "G": ("F-G",)}, 7, 90),
}
BENT = Polygon([(0, 0), (1800, 0), (1800, 500), (500, 500), (500, 1800), (0, 1800)])


def make_cave(style, seed: int = 0) -> Map:
    """A cave in the shape of an L, with doors at both ends and a rock inside."""
    return Map(
        (
            Area("hall", next_to(BENT, "right", 512, 400, shift=-650)),
            Area("cave", BENT, geometry=style),
            Void(rect(250, 900, 100, 100)),
            Area("far", next_to(BENT, "above", 300, 300, gap=100, shift=-650)),
            Opening("hall", "cave"),
            Corridor("cave", "far"),
            Thing("PLAYER1_START", 2000, 250),
            Reaches("PLAYER1_START", "far"),
            ScatteredThings("IMP", "cave", 5),
            Obstacles("cave", 1, footprint=(32, 32)),
        ),
        seed=seed,
    )


@pytest.mark.parametrize("seed", range(4))
@pytest.mark.parametrize("name", STYLES)
def test_players_reach_all_of_a_cave(name, seed):
    example = make_cave(STYLES[name], seed)
    region = example.plan().region("cave")

    assert not [str(one) for one in example.problems() if one.is_error]
    assert region.geom_type == "Polygon"
    assert region.area < 0.95 * BENT.area
    assert BENT.buffer(3).covers(region)  # They reach into passages by 2 units.


@pytest.mark.parametrize("name", STYLES)
def test_caves_go_around_voids(name):
    """The only ways are above and below a wall across the cave."""
    parts = (
        Area("cave", rect(0, 0, 1600, 1000), geometry=STYLES[name]),
        Void(rect(0, 0, 64, 800)),
        Area("left", rect(-900, 0, 200, 200)),
        Area("right", rect(900, 0, 200, 200)),
        Opening("left", "cave"),
        Opening("right", "cave"),
        Thing("PLAYER1_START", -900, 0),
        Reaches("PLAYER1_START", "right"),
    )

    assert [Map(parts, seed=seed).problems() for seed in range(6)] == [()] * 6


@pytest.mark.parametrize("name", STYLES)
def test_saved_caves_are_the_same(name):
    example = make_cave(STYLES[name], 3)
    copy = Map.from_json(example.to_json())

    assert copy == example
    assert copy.plan().region("cave").equals(example.plan().region("cave"))


@pytest.mark.parametrize("style", [DrunkardsWalk(0.3), DrunkardsWalk(0.7)])
def test_openness_is_the_share_of_space(style):
    outline = rect(0, 0, 2048, 2048)
    cave = Map((Area("cave", outline, geometry=style),)).plan().region("cave")

    assert cave.area / outline.area == pytest.approx(style.openness, abs=0.1)


@pytest.mark.parametrize(
    "settings, message",
    [
        ({"rules": {"FF": ("F",)}}, "not a single symbol"),
        ({"rules": {"F": ()}}, "has no replacement"),
        ({"rules": {"F": ("FFFF",)}, "axiom": "F", "iterations": 12}, "grows to more"),
        ({"axiom": "+"}, "leads to no line"),
    ],
)
def test_impossible_plants(settings, message):
    with pytest.raises(InvalidValue, match=message):
        LSystem(**settings)

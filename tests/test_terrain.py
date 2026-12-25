"""Uneven floors that players can walk over."""

from __future__ import annotations

import pytest

from doomgen import (
    Area,
    CellularAutomaton,
    DiamondSquare,
    Key,
    Map,
    Opening,
    PerlinNoise,
    PoissonDisk,
    ScatteredThings,
    SimplexNoise,
    Skybox,
    Terrain,
    Theme,
    WorleyNoise,
    rect,
)

NOISES = PerlinNoise(), SimplexNoise(), WorleyNoise(), DiamondSquare()


def make_field(terrain: Terrain, seed: int = 0, **settings) -> Map:
    return Map(
        (
            Area("field", rect(0, 0, 1800, 1800), 32, 256, **settings),
            Area("gate", rect(1100, 0, 400, 300), 32, 256),
            Opening("field", "gate"),
            terrain,
            ScatteredThings("PLAYER1_START", "gate"),
            ScatteredThings("STIMPACK", terrain.areas, 20, sampling=PoissonDisk()),
        ),
        seed=seed,
    )


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("noise", NOISES, ids=lambda noise: type(noise).__name__)
def test_players_can_walk_up_every_hill(noise, seed):
    terrain = Terrain("field", noise, 4, 16)
    field = make_field(terrain, seed)

    assert field.problems() == ()
    plan = field.plan()
    steps = [f"field-terrain/{number}" for number in range(1, 4)]
    assert {*steps} <= plan.reachable("PLAYER1_START")
    floors = [plan._site.plan.config(name).floor for name in ("field", *steps)]
    assert floors == [32, 48, 64, 80]


def test_small_areas_have_fewer_steps():
    terrain = Terrain("room", levels=8)
    parts = (
        Area("room", rect(0, 0, 256, 256)),
        terrain,
        ScatteredThings("PLAYER1_START", "room"),
        ScatteredThings("STIMPACK", terrain.areas, 2),
    )
    small = Map(parts)

    assert small.problems() == ()
    assert len(small.plan().areas) < 8


def test_parts_for_all_steps_fit_small_areas():
    terrain = Terrain("room", levels=8)
    small = Map(
        (
            Area("room", rect(0, 0, 256, 256)),
            terrain,
            ScatteredThings("PLAYER1_START", "room"),
            Key("RED", areas=terrain.areas),
            Theme(floors=("FLAT14",), areas=terrain.areas),
            Skybox("room", terrain.areas),
        )
    )

    assert len(small.plan().areas) < 8
    assert small.problems() == ()


@pytest.mark.parametrize("seed", range(3))
def test_keys_can_lie_on_a_hill(seed):
    terrain = Terrain("field")
    field = make_field(terrain, seed)
    key = Key("RED", areas=("field-terrain",))
    built = Map((*field.parts, key), seed=seed).build()

    spot = built.data.things[-1]
    assert built.plan.area_at(spot.x, spot.y).startswith("field-terrain/")


def test_a_theme_can_be_for_the_steps_only():
    everywhere, on_hills = Theme(floors=("MFLR8_1",)), ("RROCK16", "RROCK19")
    themes = everywhere, Theme(floors=on_hills, areas=("field-terrain",))
    field = make_field(Terrain("field", levels=8))
    plan = Map((*themes, *field.parts)).plan()

    floors = {
        name: plan._site.plan.config(name).style.floor_texture for name in plan.areas
    }
    assert (floors.pop("field"), floors.pop("gate")) == ("MFLR8_1", "MFLR8_1")
    assert len(floors) == 7
    assert {*floors.values()} == {*on_hills}


def test_steps_are_next_to_the_ones_before():
    terrain = Terrain("field", levels=5)
    plan = make_field(terrain).plan()

    steps = ["field", *(f"field-terrain/{number}" for number in range(1, 5))]
    for level, name in enumerate(steps):
        for other in steps[level + 2 :]:
            assert not plan.touch(name, other)
    assert plan.neighbours("gate") == ("field",)


def test_caves_can_have_hills():
    field = make_field(Terrain("field", levels=3), geometry=CellularAutomaton(0.4))

    assert not [str(one) for one in field.problems() if one.is_error]

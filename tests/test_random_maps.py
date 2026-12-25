"""Maps from random parts can be played, saved and read in every engine."""

from __future__ import annotations

import random
from collections.abc import Callable

import pytest

from doomgen import (
    BSP,
    Action,
    CellularAutomaton,
    Conveyor,
    Engine,
    Exact,
    Exit,
    Grid,
    HubAndSpokes,
    Link,
    Map,
    Maze,
    MinimumSpanningTree,
    MissionGraph,
    NoiseThreshold,
    Obstacles,
    Part,
    Prim,
    RandomRooms,
    RecursiveBacktracker,
    RoomGrid,
    Rooms,
    ScatteredThings,
    SpawnSpots,
    Voronoi,
    Water,
    Zone,
    read_map,
    rect,
)

Pick = random.Random
MONSTERS = "ZOMBIEMAN", "SHOTGUN_GUY", "IMP", "DEMON"
ITEMS = "SHOTGUN", "SHELLS", "STIMPACK", "GREEN_ARMOR"
GEOMETRIES = Exact(), Voronoi(), CellularAutomaton(), NoiseThreshold()
LAYOUTS: tuple[Callable[[Pick], Part], ...] = (
    lambda pick: Rooms(
        rect(0, 0, 1600, 1600),
        pick.choice([BSP(5), Grid(2, 3), RandomRooms(4), Voronoi(6)]),
        gap=64,
        links=pick.choice([RecursiveBacktracker(), Prim(), MinimumSpanningTree()]),
        doors=pick.random(),
    ),
    lambda pick: HubAndSpokes(pick.randint(3, 6), doors=pick.random()),
    lambda pick: Maze(3, 2, gap=pick.choice([0, 64]), loops=pick.random()),
    lambda pick: RoomGrid(2, 3, 384, gap=64, floors=(0, 16, 24)),
    lambda pick: MissionGraph(
        (
            Link("room 0", "room 1"),
            Link("room 1", "room 2", lock=pick.choice(["RED", "BLUE"])),
            Link("room 1", "room 3"),
        )
    ),
)
EXTRAS: tuple[Callable[[Pick, str], Part], ...] = (
    lambda pick, room: Obstacles(room, pick.randint(1, 3), footprint=(32, 32)),
    lambda pick, room: ScatteredThings(pick.choice(MONSTERS), room, 2),
    lambda pick, room: ScatteredThings(pick.choice(ITEMS), room, at_walls=True),
)
ZDOOM_EXTRAS: tuple[Callable[[Pick, str], Part], ...] = (
    *EXTRAS,
    lambda pick, room: Water(room, pick.randint(32, 40)),
    lambda pick, room: Conveyor(room, pick.randrange(0, 360, 45)),
    lambda pick, room: Zone(room, enter=Action("Exit_Normal")),
    lambda pick, room: SpawnSpots(room, 2, "spots"),
)


def make_random_map(engine: Engine, seed: int) -> Map:
    """A player, an exit far away, and something in every room in between."""
    pick = random.Random(f"{engine} {seed}")
    layout = pick.choice(LAYOUTS)(pick)
    rooms = [area for area in Map((layout,)).plan().areas if "-" not in area]
    first, *others, last = sorted(rooms)
    extras = ZDOOM_EXTRAS if engine.limits is None else EXTRAS
    return Map(
        (
            layout,
            ScatteredThings("PLAYER1_START", first),
            Exit(last),
            *(pick.choice(extras)(pick, room) for room in others),
        ),
        geometry=pick.choice(GEOMETRIES),
        engine=engine,
        seed=seed,
    )


@pytest.mark.parametrize("seed", range(12))
@pytest.mark.parametrize("engine", Engine)
def test_random_maps(engine, seed, tmp_path):
    example = make_random_map(engine, seed)
    errors = [problem for problem in example.problems() if problem.is_error]
    assert errors == []

    built = example.build()
    copy = Map.from_json(example.to_json())
    built.save(tmp_path / "map.wad", nodes=False)
    found = read_map(tmp_path / "map.wad")

    assert copy == example == Map.from_wad(tmp_path / "map.wad")
    lumps = built.data.format.write(built.data)
    assert copy.build().data.format.write(copy.build().data) == lumps
    assert found.format.write(found) == lumps

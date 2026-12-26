"""Build one level from the algorithms that you pick.

One algorithm finds the rooms, one picks the ways between them, one shapes the walls
and one spreads the enemies. Any of them works with any other.

Usage:
    python examples/algorithms.py
    python examples/algorithms.py --rooms voronoi --links wilson --walls noise
"""

from __future__ import annotations

import argparse
from pathlib import Path

from doomgen import (
    BSP,
    AldousBroder,
    CellularAutomaton,
    DiffusionLimitedAggregation,
    DrunkardsWalk,
    Exact,
    Exit,
    Grid,
    Halton,
    HuntAndKill,
    Kruskal,
    LSystem,
    Map,
    MidpointDisplacement,
    MinimumSpanningTree,
    NoiseThreshold,
    PoissonDisk,
    Prim,
    RandomRooms,
    RecursiveBacktracker,
    RecursiveDivision,
    Rooms,
    ScatteredThings,
    Voronoi,
    Wilson,
    rect,
)

OUTPUT = Path(__file__).resolve().parent / "output" / "algorithms.wad"
ROOMS = {
    "bsp": BSP(8, 384),
    "grid": Grid(3, 3),
    "random": RandomRooms(8, 384, 640),
    "voronoi": Voronoi(8),
}
LINKS = {
    "backtracker": RecursiveBacktracker(),
    "hunt-and-kill": HuntAndKill(),
    "prim": Prim(),
    "kruskal": Kruskal(),
    "wilson": Wilson(),
    "aldous-broder": AldousBroder(),
    "division": RecursiveDivision(),
    "shortest": MinimumSpanningTree(),
}
WALLS = {
    "exact": Exact(),
    "cellular": CellularAutomaton(),
    "walk": DrunkardsWalk(0.6),
    "aggregation": DiffusionLimitedAggregation(0.5),
    "noise": NoiseThreshold(),
    "midpoint": MidpointDisplacement(),
    "l-system": LSystem(),
}
SAMPLINGS = {"poisson": PoissonDisk(), "halton": Halton()}


def make_level(
    rooms: str = "bsp",
    links: str = "backtracker",
    walls: str = "cellular",
    sampling: str = "poisson",
    seed: int = 0,
) -> Map:
    layout = Rooms(
        rect(0, 0, 2560, 2560),
        ROOMS[rooms],
        links=LINKS[links],
        gap=96,
        loops=0.1,
        locks=("RED",),
    )
    names = [f"room {number}" for number in range(4)]
    return Map(
        (
            layout,
            ScatteredThings("PLAYER1_START", "room 0"),
            *(
                ScatteredThings("IMP", name, 2, sampling=SAMPLINGS[sampling])
                for name in names[1:]
            ),
            Exit(names[-1]),
        ),
        geometry=WALLS[walls],
        seed=seed,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--rooms", choices=ROOMS, default="bsp")
    parser.add_argument("--links", choices=LINKS, default="backtracker")
    parser.add_argument("--walls", choices=WALLS, default="cellular")
    parser.add_argument("--sampling", choices=SAMPLINGS, default="poisson")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    level = make_level(args.rooms, args.links, args.walls, args.sampling, args.seed)
    level.build().save(args.output)
    print(f"Wrote {args.output}")

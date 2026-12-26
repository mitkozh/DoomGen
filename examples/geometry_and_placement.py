"""A hall with obstacles, side rooms and two players that start far apart.

Areas and the ways between them come first. What depends on the finished walls,
such as starts that are a long walk apart, comes from the plan of the map so far.

Usage:
    python examples/geometry_and_placement.py --seed 7
"""

from __future__ import annotations

import argparse
from pathlib import Path

from doomgen import (
    Area,
    Corridor,
    Door,
    Map,
    Obstacles,
    Opening,
    ProceduralMapBuilder,
    ScatteredThings,
    Stairs,
    Style,
    Thing,
    circle,
    rect,
)
from doomgen.engine import SectorSpecial

OUTPUT = Path(__file__).resolve().parent / "output" / "geometry_and_placement.wad"


def make_map(seed: int = 42) -> Map:
    builder = ProceduralMapBuilder(seed=seed)
    builder.add(
        Area("hall", rect(0, 0, 1600, 1200), 0, 192, Style("FLOOR4_8")),
        Area(
            "pool",
            circle(1150, 0, 400),
            -16,
            160,
            Style("NUKAGE1"),
            special=SectorSpecial.DAMAGE_5,
            mode="claim_void",
        ),
        Area("deck", rect(-1120, 0, 320, 320), 64, 224, Style("RROCK19")),
        Area("closet", rect(0, -960, 320, 256), 0, 160, Style("CEIL5_1")),
        Opening("hall", "pool"),
        Stairs("hall", "deck", name="stairs"),
        Door("hall", "stairs/1"),
        Corridor("hall", "closet", style=Style("CEIL3_5")),
        Obstacles(
            "hall",
            10,
            height=64,
            footprint=(96, 96),
            kinds=("box", "circle"),
            rotate=True,
            style=Style("CRATOP2", wall_texture="CRATE1"),
        ),
    )
    plan = builder.plan()
    [((x, y), (other_x, other_y))] = plan.spawn_pairs("hall", 1, min_distance=1000)
    builder.add(
        Thing("PLAYER1_START", x, y),
        Thing("PLAYER2_START", other_x, other_y),
        Thing("MEDIKIT", *plan.center("pool")),
        Thing("SHOTGUN", *plan.center("closet")),
        Thing("IMP", *plan.center("deck")),
        ScatteredThings("STIMPACK", "hall", 6),
    )
    return builder.map()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    make_map(args.seed).build().save(args.output)
    print(f"Wrote {args.output}")

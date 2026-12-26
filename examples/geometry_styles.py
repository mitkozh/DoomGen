"""Build one map with exact, Voronoi and mixed walls.

A map is plain data, so only the geometry settings differ between the three.

Usage:
    python examples/geometry_styles.py
    python examples/geometry_styles.py --style voronoi --seed 3
"""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path

from shapely.geometry import Point, box

from doomgen import (
    Area,
    Corridor,
    Door,
    Exact,
    Map,
    Opening,
    Stairs,
    Style,
    Thing,
    Voronoi,
)

OUTPUT = Path(__file__).resolve().parent / "output" / "geometry_styles.wad"
CAVES = {"cave", "grotto"}
ROCK = Style("FLAT10", "FLAT10", "ASHWALL2", light_level=144)

MAP = Map(
    (
        Area("hall", box(-500, -400, 300, 400)),
        Area("armory", box(300, -250, 800, 250)),
        Area("cave", box(-1200, -350, -500, 350), style=ROCK),
        Area("grotto", Point(-100, 1000).buffer(280), 48, 192, style=ROCK),
        Area("vault", box(-300, -1200, 300, -800)),
        Area("pool", Point(-100, 0).buffer(120), -16, style=Style("NUKAGE1")),
        Door("hall", "armory"),
        Opening("hall", "cave"),
        Opening("hall", "pool"),
        Stairs("hall", "grotto", steps=3),
        Corridor("hall", "vault"),
        Thing("PLAYER1_START", -400, -300, angle=45),
        Thing("SHOTGUN", 550, 0),
        Thing("IMP", -900, 0),
        Thing("IMP", -100, 1000, angle=270),
    ),
    bounds=(-1400, -1400, 1400, 1400),
)


def with_style(name: str, seed: int = 0) -> Map:
    """The example map with `exact`, `voronoi` or `mixed` geometry."""
    if name == "mixed":
        parts = tuple(
            replace(part, geometry=Voronoi())
            if isinstance(part, Area) and part.name in CAVES
            else part
            for part in MAP.parts
        )
        return replace(MAP, parts=parts, seed=seed)
    geometry = {"exact": Exact(), "voronoi": Voronoi()}[name]
    return replace(MAP, geometry=geometry, seed=seed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument(
        "--style", choices=("exact", "voronoi", "mixed"), default="mixed"
    )
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    with_style(args.style, args.seed).build().save(args.output)
    print(f"Wrote {args.output}")

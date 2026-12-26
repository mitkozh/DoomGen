"""A maze with a hidden key and a locked goal, for agents that search and remember.

The seed decides the walls, the enemies and where the key is. The map ends once a
player stands on the exit.

Usage:
    python examples/key_maze.py --seed 7
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from doomgen import (
    Area,
    Door,
    Exit,
    Key,
    Map,
    Maze,
    ScatteredThings,
    Style,
    Thing,
    rect,
)

OUTPUT = Path(__file__).resolve().parent / "output" / "key_maze.wad"
ENEMIES = ("IMP", "SHOTGUN_GUY", "ZOMBIEMAN")
PICKUPS = ("MEDIKIT", "SHELLS", "CLIP")


@dataclass(frozen=True)
class MazeSettings:
    columns: int = 5
    rows: int = 5
    cell_size: int = 256
    enemies: int = 3
    """Of every kind."""
    pickups: int = 2
    """Of every kind."""
    seed: int = 42


def make_maze(settings: MazeSettings) -> Map:
    size = settings.cell_size
    maze = Maze(settings.columns, settings.rows, size)
    start, last = maze.room(0, 0), maze.room(-1, -1)
    x, y = maze.center(-1, -1)
    rooms = tuple(room for room in maze.rooms if room != start)

    return Map(
        (
            maze,
            Area("goal", rect(x + size, y, size, size), style=Style("CEIL5_1")),
            Door(last, "goal", 96, lock="RED"),
            Key("RED"),
            Exit("goal"),
            Thing("PLAYER1_START", *maze.center(0, 0), angle=90),
            *(ScatteredThings(kind, rooms, settings.enemies) for kind in ENEMIES),
            *(ScatteredThings(kind, rooms, settings.pickups) for kind in PICKUPS),
        ),
        seed=settings.seed,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    make_maze(MazeSettings(seed=args.seed)).build().save(args.output)
    print(f"Wrote {args.output}")

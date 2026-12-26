"""An arena that is the same for every team, for agents that compete.

The base is described once and repeated around the middle, so that no team has an
advantage. Its gate is open while somebody stands on the plate next to it, so one
player has to let the other one out.

Usage:
    python examples/team_arena.py --teams 4
"""

from __future__ import annotations

import argparse
from pathlib import Path

from doomgen import (
    HELL,
    Action,
    Area,
    AutoPassage,
    Corridor,
    Door,
    Held,
    Map,
    Symmetric,
    Thing,
    Void,
    Zone,
    circle,
    rect,
)

OUTPUT = Path(__file__).resolve().parent / "output" / "team_arena.wad"
PLATE = rect(-1184, 96, 96, 96)

TEAM = (
    Area("base", rect(-1280, 0, 512, 512)),
    Area("armory", rect(-1280, 640, 384, 384), 48, 176),
    AutoPassage("base", "armory"),
    Corridor("base", "arena", 192, name="tunnel"),
    Door(
        "tunnel",
        "base",
        192,
        name="gate",
        action=None,
        tag="gate",
        needs=(Held(("plate",)),),
    ),
    Zone(
        "base",
        PLATE,
        enter=Action("Door_Open", tag="gate"),
        leave=Action("Door_Close", tag="gate"),
        name="plate",
    ),
    Thing("PLAYER1_START", -1408, 64),
    Thing("PLAYER2_START", -1408, -64),
    Thing("SHOTGUN", -1280, 0),
    Thing("ROCKET_LAUNCHER", -1280, 640),
    Void(rect(-320, 192, 96, 96)),
    Thing("MEDIKIT", -384, -128),
)


def make_arena(teams: int = 2) -> Map:
    """An arena for two or four teams with two players each."""
    return Map(
        (
            Area("arena", circle(0, 0, 640), -32, 224),
            Symmetric(TEAM, teams, shared=("arena",)),
            HELL,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--teams", type=int, choices=(2, 4), default=2)
    args = parser.parse_args()
    make_arena(args.teams).build().save(args.output)
    print(f"Wrote {args.output}")

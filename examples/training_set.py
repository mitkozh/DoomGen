"""Missions that get harder, for agents that learn from many maps.

Every map has more rooms, doors and enemies than the ones before it. A manifest
says what is in each map, and a config lets ViZDoom load it.

Usage:
    python examples/training_set.py --count 20 --workers 4
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path
from typing import Any

from doomgen import (
    Batch,
    Exit,
    Link,
    Map,
    MapPlan,
    MissionGraph,
    ScatteredThings,
    Thing,
)

OUTPUT = Path(__file__).resolve().parent / "output" / "training_set"
COLORS = ("RED", "BLUE", "YELLOW")
CONFIG = {
    "episode_timeout": 4200,
    "living_reward": -0.001,
    "map_exit_reward": 1,
    "window_visible": False,
}


def make_mission(seed: int, rooms: int, locks: int, enemies: int) -> Map:
    """A main way from the start to the exit with side rooms along it.

    Each lock on the main way opens with a key from one of the rooms before it.
    """
    rng = random.Random(seed)
    names = ["start", *(f"room {number}" for number in range(1, rooms - 1)), "goal"]
    side_rooms = rng.sample(range(1, rooms - 1), k=(rooms - 2) // 3)
    way = [name for number, name in enumerate(names) if number not in side_rooms]
    locked = dict(zip(rng.sample(way[1:], k=locks), COLORS, strict=False))
    links = [
        *(
            Link(start, end, lock=locked.get(end))
            for start, end in zip(way, way[1:], strict=False)
        ),
        *(Link(rng.choice(way[:-1]), names[number]) for number in side_rooms),
    ]
    mission = MissionGraph(tuple(links))
    others = tuple(name for name in mission.rooms if name != "start")
    return Map(
        (
            mission,
            Thing("PLAYER1_START", *mission.at),
            Exit("goal"),
            ScatteredThings("IMP", others, enemies, far_from="start", distance=512),
        ),
        seed=seed,
    )


def draw_parameters(rng: random.Random, number: int) -> dict[str, Any]:
    level = number // 5
    return {
        "rooms": min(4 + level + rng.randint(0, 2), 16),
        "locks": min(level, len(COLORS), 2 + level // 3),
        "enemies": 1 + level,
    }


def is_long_enough(plan: MapPlan) -> bool:
    return plan.distance("start", "goal") >= 1000


def make_batch(count: int, seed: int = 0) -> Batch:
    rules = (is_long_enough,)
    return Batch(make_mission, draw_parameters, count, rules, seed, config=CONFIG)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    make_batch(args.count, args.seed).save(args.output, args.workers)
    print(f"Wrote {args.count} maps to {args.output}")

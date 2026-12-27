"""An agent that plays a new maze in every episode.

Other processes make the next mazes while it plays. This agent just walks around, but
the loop is the same for one that learns. It needs ViZDoom.

Usage:
    python examples/endless_maps.py --episodes 20 --workers 2
"""

from __future__ import annotations

import argparse
import random
import tempfile
from collections.abc import Iterator
from itertools import islice
from typing import Any

from doomgen import Batch, Exit, Map, Maze, ScatteredThings

ENDLESS = 10**9
CONFIG = {
    "available_buttons": ["MOVE_FORWARD", "TURN_LEFT", "TURN_RIGHT", "USE"],
    "episode_timeout": 1050,
    "map_exit_reward": 1,
    "window_visible": False,
}


def make_maze(seed: int, size: int) -> Map:
    maze = Maze(size, size)
    start = ScatteredThings("PLAYER1_START", maze.room(0, 0))
    return Map((maze, start, Exit(maze.room(-1, -1))), seed=seed)


def draw_size(rng: random.Random, number: int) -> dict[str, Any]:
    return {"size": rng.randint(2, 3)}


def make_batch(seed: int = 0) -> Batch:
    return Batch(make_maze, draw_size, ENDLESS, seed=seed, config=CONFIG, nodes=False)


def play(batch: Batch, episodes: int, workers: int) -> Iterator[tuple[int, float]]:
    """The size and the reward of every episode."""
    from vizdoom import DoomGame

    actions = [[button == other for other in range(4)] for button in range(4)]
    with tempfile.TemporaryDirectory() as folder:
        for path, parameters in islice(batch.stream(folder, workers), episodes):
            game = DoomGame()
            game.load_config(str(path.with_suffix(".cfg")))
            game.init()
            while not game.is_episode_finished():
                game.make_action(random.choice(actions), random.randint(1, 20))
            reward = game.get_total_reward()
            game.close()
            yield parameters["size"], reward


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--episodes", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    results = play(make_batch(args.seed), args.episodes, args.workers)
    for number, (size, reward) in enumerate(results, 1):
        print(f"Episode {number}: reward {reward:g} in a maze of {size} by {size}")

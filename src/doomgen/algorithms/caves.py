"""Algorithms that open some cells of a grid, as in caves and tunnels."""

from __future__ import annotations

from typing import Any, TypeAlias

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import convolve, label

Cells: TypeAlias = NDArray[Any]
"""Whether each cell of a grid is open."""

STEPS = np.array([(1, 0), (-1, 0), (0, 1), (0, -1)])
CLOSE = np.ones((3, 3), int)
WIDE = np.pad(CLOSE, 1, constant_values=1)
WIDE[::4, ::4] = 0


def cellular_automaton(
    space: Cells,
    walls: float,
    pillars: int,
    steps: int,
    rng: np.random.Generator,
    keep: Cells,
) -> Cells:
    """Random walls that grow together by the 4-5 rule.

    A cell is a wall if at least 5 of the 9 cells in and around it are. In the first
    steps, `pillars` of them, walls also grow in the middle of open places.
    """
    solid = ~space | (rng.random(space.shape) < walls)
    for step in range(pillars + steps):
        solid &= ~keep
        grown = convolve(solid.astype(int), CLOSE, mode="constant", cval=1) >= 5
        if step < pillars:
            grown |= convolve(solid.astype(int), WIDE, mode="constant", cval=1) <= 2
        solid = grown | ~space
    return ~solid | (keep & space)


def drunkards_walk(
    space: Cells,
    start: tuple[int, int],
    count: int,
    straight: float,
    rng: np.random.Generator,
) -> Cells:
    """Up to `count` cells that a random walk goes through.

    It takes the same direction as before with a chance of `straight`.
    """
    space, start = _close_edge(_piece_at(space, start)), (start[0] + 1, start[1] + 1)
    count = min(count, int(space.sum()))
    opened = np.zeros_like(space)
    opened[start] = True
    left = count - 1
    here = np.array(start)
    step = STEPS[rng.integers(4)]
    while left > 0:
        if rng.random() >= straight or not space[tuple(here + step)]:
            step = STEPS[rng.integers(4)]
        if not space[tuple(here + step)]:
            continue
        here = here + step
        if not opened[tuple(here)]:
            opened[tuple(here)] = True
            left -= 1
    return opened[1:-1, 1:-1]


def diffusion_limited_aggregation(
    space: Cells, start: tuple[int, int], count: int, rng: np.random.Generator
) -> Cells:
    """Up to `count` cells, each where a random walk first meets those before.

    The branches keep others from getting between them, like in frost.
    """
    space, start = _close_edge(_piece_at(space, start)), (start[0] + 1, start[1] + 1)
    count = min(count, int(space.sum()))
    moves = [int(step) for step in STEPS @ (space.shape[1], 1)]
    is_space = space.ravel().tolist()
    opened = [False] * space.size
    opened[start[0] * space.shape[1] + start[1]] = True
    cells = np.flatnonzero(space)
    for _ in range(count - 1):
        here = int(rng.choice(cells))
        while opened[here]:
            here = int(rng.choice(cells))
        while not any(opened[here + move] for move in moves):
            for turn in rng.integers(4, size=64).tolist():
                if is_space[here + moves[turn]]:
                    here += moves[turn]
                    if any(opened[here + move] for move in moves):
                        break
        opened[here] = True
    return np.array(opened).reshape(space.shape)[1:-1, 1:-1]


def _close_edge(space: Cells) -> Cells:
    """The same cells with walls around them, so that no walk leaves the grid."""
    return np.pad(space, 1, constant_values=False)


def _piece_at(space: Cells, start: tuple[int, int]) -> Cells:
    """The cells that are connected to a start."""
    numbers = np.zeros(space.shape, np.int32)
    label(space, output=numbers)
    piece: Cells = numbers == numbers[start]
    return piece

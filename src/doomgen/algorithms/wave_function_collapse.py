"""Wave Function Collapse, which fills a grid with tiles that fit together."""

from __future__ import annotations

from collections import deque
from typing import Any

import numpy as np
from numpy.typing import NDArray

DIRECTIONS = ((1, 0), (0, 1), (-1, 0), (0, -1))
"""To the right, up, to the left and down."""


def collapse(
    possible: NDArray[Any],
    fits: NDArray[Any],
    weights: NDArray[Any],
    rng: np.random.Generator,
) -> NDArray[Any] | None:
    """The tile of each cell, or None if it got to a place where nothing fits.

    `possible[x, y, tile]` says what can be in a cell at the start, and
    `fits[direction, tile, other]` which other tile can be next to one.
    """
    wave = possible.copy()
    if not _propagate(wave, fits, [*np.ndindex(wave.shape[:2])]):
        return None
    # A tiny random part decides between cells that are equally uncertain.
    noise = rng.random(wave.shape[:2]) * 1e-6
    while (wave.sum(axis=2) > 1).any():
        uncertainty = np.where(
            wave.sum(axis=2) > 1, _entropy(wave, weights) + noise, np.inf
        )
        cell = np.unravel_index(uncertainty.argmin(), uncertainty.shape)
        chances = wave[cell] * weights
        tile = rng.choice(len(weights), p=chances / chances.sum())
        wave[cell] = False
        wave[cell][tile] = True
        if not _propagate(wave, fits, [(int(cell[0]), int(cell[1]))]):
            return None
    chosen: NDArray[Any] = wave.argmax(axis=2)
    return chosen


def _entropy(wave: NDArray[Any], weights: NDArray[Any]) -> NDArray[Any]:
    """How uncertain each cell is."""
    total = wave @ weights
    entropy: NDArray[Any] = np.log(total) - wave @ (weights * np.log(weights)) / total
    return entropy


def _propagate(
    wave: NDArray[Any], fits: NDArray[Any], changed: list[tuple[int, int]]
) -> bool:
    """Rule out what does not fit next to the changed cells; False if nothing is left."""
    waiting = deque(changed)
    while waiting:
        x, y = waiting.popleft()
        if not wave[x, y].any():
            return False
        for fitting, (right, up) in zip(fits, DIRECTIONS, strict=True):
            other = x + right, y + up
            if not (0 <= other[0] < wave.shape[0] and 0 <= other[1] < wave.shape[1]):
                continue
            allowed = wave[other] & fitting[wave[x, y]].any(axis=0)
            if (allowed != wave[other]).any():
                wave[other] = allowed
                waiting.append(other)
    return True

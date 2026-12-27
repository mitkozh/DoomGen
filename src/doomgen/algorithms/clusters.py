"""Groups of points that are close together."""

from __future__ import annotations

from typing import Any

import numpy as np
from numpy.typing import NDArray

ROUNDS = 50


def k_means(
    points: NDArray[Any], count: int, rng: np.random.Generator
) -> NDArray[np.float64]:
    """The middles of `count` groups of points, found by Lloyd's algorithm.

    It starts from points that are far from each other.
    """
    middles = points[[rng.integers(len(points))]].astype(float)
    while len(middles) < count:
        distances = _distances(points, middles).min(axis=1)
        middles = np.vstack([middles, points[distances.argmax()]])
    for _ in range(ROUNDS):
        groups = _distances(points, middles).argmin(axis=1)
        moved = np.array(
            [
                points[groups == number].mean(axis=0)
                if number in groups
                else middles[number]
                for number in range(count)
            ]
        )
        if np.array_equal(moved, middles):
            break
        middles = moved
    return middles


def _distances(points: NDArray[Any], middles: NDArray[Any]) -> NDArray[Any]:
    """The squared distance of every point to every middle."""
    squares: NDArray[Any] = ((points[:, None] - middles[None]) ** 2).sum(axis=2)
    return squares

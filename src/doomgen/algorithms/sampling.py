"""Algorithms that spread points over a space."""

from __future__ import annotations

import math
from abc import abstractmethod
from dataclasses import dataclass
from typing import Annotated, Any

import numpy as np
import shapely
from numpy.typing import NDArray
from scipy.stats import qmc

from doomgen.algorithms.tessellation import lloyd_relax, sample_points
from doomgen.shapes import Region, polygons
from doomgen.storage import AtLeast, Storable

TRIES = 30
"""Random points to try for each one before the space counts as full."""


@dataclass(frozen=True)
class Sampling(Storable, is_base=True):
    """Picks points in a space."""

    @abstractmethod
    def sample(
        self, space: Region, count: int, spacing: float, rng: np.random.Generator
    ) -> NDArray[Any]:
        """Up to `count` points, which are `spacing` apart if the algorithm can do it."""


@dataclass(frozen=True)
class UniformRandom(Sampling):
    """Every point has the same chance, so some end up close together."""

    def sample(
        self, space: Region, count: int, spacing: float, rng: np.random.Generator
    ) -> NDArray[Any]:
        return sample_points(space, count, rng)


@dataclass(frozen=True)
class DartThrowing(Sampling):
    """Random points, without those that are too close to one before."""

    def sample(
        self, space: Region, count: int, spacing: float, rng: np.random.Generator
    ) -> NDArray[Any]:
        found = np.empty((0, 2))
        for point in sample_points(space, TRIES * count, rng):
            if len(found) == count:
                break
            if np.all(np.hypot(*(found - point).T) >= spacing):
                found = np.vstack([found, point])
        return found


@dataclass(frozen=True)
class PoissonDisk(Sampling):
    """Random points that fill the space with even gaps, from Bridson's algorithm."""

    tries: Annotated[int, AtLeast(1)] = TRIES
    """New points to try around each one."""

    def sample(
        self, space: Region, count: int, spacing: float, rng: np.random.Generator
    ) -> NDArray[Any]:
        if space.is_empty or count < 1:
            return np.empty((0, 2))
        grid = _Background(spacing)
        points = []
        for piece in polygons(space):
            first = sample_points(piece, 1, rng)[0]
            if grid.is_free(first):
                grid.add(first)
                points.append(first)
        active = [*points]
        while active:
            index = int(rng.integers(len(active)))
            # Uniform in the ring between one and two times the spacing.
            far = spacing * np.sqrt(rng.uniform(1, 4, self.tries))
            turn = rng.uniform(0, 2 * math.pi, self.tries)
            around = active[index] + np.c_[far * np.cos(turn), far * np.sin(turn)]
            inside = around[shapely.contains_xy(space, *around.T)]
            free = next((point for point in inside if grid.is_free(point)), None)
            if free is None:
                active.pop(index)
                continue
            grid.add(free)
            points.append(free)
            active.append(free)
        chosen = rng.permutation(len(points))[:count]
        return np.array(points)[chosen]


@dataclass(frozen=True)
class LloydRelaxation(Sampling):
    """Points that are spread as evenly as possible, in the middle of Voronoi cells."""

    def sample(
        self, space: Region, count: int, spacing: float, rng: np.random.Generator
    ) -> NDArray[Any]:
        return lloyd_relax(space, count, rng)


@dataclass(frozen=True)
class Halton(Sampling):
    """A low-discrepancy sequence, which covers the space evenly but looks random."""

    def sample(
        self, space: Region, count: int, spacing: float, rng: np.random.Generator
    ) -> NDArray[Any]:
        if space.is_empty or count < 1:
            return np.empty((0, 2))
        left, bottom, right, top = space.bounds
        sequence = qmc.Halton(2, seed=int(rng.integers(2**31)))
        found = np.empty((0, 2))
        for _ in range(TRIES):
            points = qmc.scale(sequence.random(4 * count), (left, bottom), (right, top))
            inside = points[shapely.contains_xy(space, *points.T)]
            found = np.vstack([found, inside])
            if len(found) >= count:
                break
        return found[:count]


class _Background:
    """A grid with at most one point in each cell, to find close ones quickly."""

    def __init__(self, spacing: float):
        self._spacing = spacing
        self._size = spacing / math.sqrt(2)
        self._points: dict[tuple[int, int], NDArray[Any]] = {}

    def add(self, point: NDArray[Any]) -> None:
        self._points[self._cell(point)] = point

    def is_free(self, point: NDArray[Any]) -> bool:
        """Whether no other point is closer than the spacing."""
        x, y = self._cell(point)
        near = (
            self._points.get((x + right, y + up))
            for right in range(-2, 3)
            for up in range(-2, 3)
        )
        return all(
            math.dist(point, other) >= self._spacing
            for other in near
            if other is not None
        )

    def _cell(self, point: NDArray[Any]) -> tuple[int, int]:
        return math.floor(point[0] / self._size), math.floor(point[1] / self._size)

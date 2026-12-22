"""Coherent noise, which changes smoothly from place to place."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from typing import Annotated, Any, TypeAlias

import numpy as np
from numpy.typing import NDArray
from scipy.ndimage import map_coordinates
from scipy.spatial import KDTree

from doomgen.storage import AtLeast, Between, Storable

Values: TypeAlias = NDArray[Any]

SKEW = (np.sqrt(3) - 1) / 2
UNSKEW = (3 - np.sqrt(3)) / 6


@dataclass(frozen=True)
class Noise(Storable, is_base=True):
    """Gives every place a number from about -1 to 1."""

    @abstractmethod
    def sample(self, x: Values, y: Values, rng: np.random.Generator) -> Values:
        """The numbers at some places, which belong to the same noise."""


@dataclass(frozen=True)
class FractalNoise(Noise, is_base=True):
    """Layers of noise that get finer and weaker, called fractional Brownian motion."""

    scale: Annotated[float, AtLeast(1)] = 256
    """Size of the largest features."""
    octaves: Annotated[int, Between(1, 12)] = 3
    """How many layers there are."""
    persistence: Annotated[float, Between(0, 1)] = 0.5
    """Strength of each layer compared to the one before."""
    lacunarity: Annotated[float, AtLeast(1)] = 2
    """How much finer each layer is than the one before."""

    def sample(self, x: Values, y: Values, rng: np.random.Generator) -> Values:
        total = np.zeros(np.shape(x))
        strengths = self.persistence ** np.arange(self.octaves)
        for octave, strength in enumerate(strengths):
            finer = self.lacunarity**octave / self.scale
            total += strength * self.layer(x * finer, y * finer, rng)
        layered: Values = total / strengths.sum()
        return layered

    @abstractmethod
    def layer(self, x: Values, y: Values, rng: np.random.Generator) -> Values:
        """One layer whose features have a size of about 1."""


@dataclass(frozen=True)
class PerlinNoise(FractalNoise):
    """Smooth hills and valleys, from Perlin's improved noise."""

    def layer(self, x: Values, y: Values, rng: np.random.Generator) -> Values:
        # The third dimension is a random height, off the grid where noise is 0.
        return perlin(x, y, np.full(np.shape(x), rng.random()), rng.permutation(256))


@dataclass(frozen=True)
class SimplexNoise(FractalNoise):
    """Smooth hills like Perlin noise, with less of a pattern along the axes."""

    def layer(self, x: Values, y: Values, rng: np.random.Generator) -> Values:
        shift = rng.random(2)
        return simplex(x + shift[0], y + shift[1], rng.permutation(256))


@dataclass(frozen=True)
class WorleyNoise(FractalNoise):
    """Round cells like bubbles, from the distance to the closest random point."""

    octaves: Annotated[int, Between(1, 12)] = 1

    def layer(self, x: Values, y: Values, rng: np.random.Generator) -> Values:
        places = np.stack([x, y], axis=-1)
        cells = np.unique(np.floor(places.reshape(-1, 2)), axis=0)
        around = np.indices((5, 5)).reshape(2, -1).T - 2
        corners = np.unique((cells[:, None] + around).reshape(-1, 2), axis=0)
        points = KDTree(corners + rng.random(corners.shape))
        distances = np.asarray(points.query(places)[0])
        values: Values = np.minimum(2 * distances - 1, 1)
        return values


@dataclass(frozen=True)
class DiamondSquare(Noise):
    """A rugged landscape, from the diamond-square algorithm."""

    smoothness: Annotated[float, Between(0, 1)] = 0.5
    """How much weaker small bumps are than large ones; 0 is the roughest."""
    detail: Annotated[int, Between(1, 10)] = 6
    """How often the landscape is refined."""

    def sample(self, x: Values, y: Values, rng: np.random.Generator) -> Values:
        heights = diamond_square(self.detail, self.smoothness, rng)
        size = max(np.ptp(x), np.ptp(y), 1) / (len(heights) - 1)
        places = [(y - np.min(y)) / size, (x - np.min(x)) / size]
        strongest = max(float(np.abs(heights).max()), 1e-9)
        found: Values = map_coordinates(heights / strongest, places, order=1)
        return found


def perlin(x: Values, y: Values, z: Values, permutation: Values) -> Values:
    """Perlin's improved noise from 2002."""
    p = np.tile(permutation, 2)
    whole = [np.floor(axis).astype(int) for axis in (x, y, z)]
    left = [axis - floor for axis, floor in zip((x, y, z), whole, strict=True)]
    i, j, k = (floor & 255 for floor in whole)
    u, v, w = (t**3 * (t * (t * 6 - 15) + 10) for t in left)

    def corner(right: int, up: int, above: int) -> Values:
        number = p[p[p[i + right] + j + up] + k + above]
        return _slope(number, left[0] - right, left[1] - up, left[2] - above)

    def layer(above: int) -> Values:
        rows = [_blend(u, corner(0, up, above), corner(1, up, above)) for up in (0, 1)]
        return _blend(v, rows[0], rows[1])

    return _blend(w, layer(0), layer(1))


def _slope(number: Values, x: Values, y: Values, z: Values) -> Values:
    """How far a place is along one of 12 directions."""
    h = number & 15
    u = np.where(h < 8, x, y)
    v = np.where(h < 4, y, np.where((h == 12) | (h == 14), x, z))
    slope: Values = np.where(h & 1, -u, u) + np.where(h & 2, -v, v)
    return slope


def _blend(t: Values, start: Values, end: Values) -> Values:
    blended: Values = start + t * (end - start)
    return blended


def simplex(x: Values, y: Values, permutation: Values) -> Values:
    """Simplex noise after the public domain code of Stefan Gustavson."""
    p = np.tile(permutation, 2)
    skewed = (x + y) * SKEW
    i, j = (np.floor(axis + skewed).astype(int) for axis in (x, y))
    back = (i + j) * UNSKEW
    x0, y0 = x - i + back, y - j + back
    is_lower = x0 > y0
    total = np.zeros(np.shape(x))
    for right, up in ((0, 0), (is_lower * 1, ~is_lower * 1), (1, 1)):
        dx = x0 - right + (right + up) * UNSKEW
        dy = y0 - up + (right + up) * UNSKEW
        number = p[(i & 255) + right + p[(j & 255) + up]]
        near = np.maximum(0.5 - dx**2 - dy**2, 0)
        total += near**4 * _tilt(number, dx, dy)
    return 40 * total


def _tilt(number: Values, x: Values, y: Values) -> Values:
    """How far a place is along one of 8 directions."""
    h = number & 7
    u, v = np.where(h < 4, x, y), np.where(h < 4, y, x)
    slope: Values = np.where(h & 1, -u, u) + 2 * np.where(h & 2, -v, v)
    return slope


def diamond_square(detail: int, smoothness: float, rng: np.random.Generator) -> Values:
    """Heights on a square with `2**detail + 1` points on each side."""
    size = 2**detail
    heights = np.zeros((size + 1, size + 1))
    heights[::size, ::size] = rng.uniform(-1, 1, (2, 2))
    strength = 1.0
    step = size
    while step > 1:
        half = step // 2
        strength *= 2**-smoothness
        corners = heights[::step, ::step]
        middles = (corners[:-1, :-1] + corners[1:, :-1]) + (
            corners[:-1, 1:] + corners[1:, 1:]
        )
        jitter = rng.uniform(-strength, strength, middles.shape)
        heights[half::step, half::step] = middles / 4 + jitter
        _fill_diamonds(heights, half, strength, rng)
        step = half
    return heights


def _fill_diamonds(
    heights: Values, half: int, strength: float, rng: np.random.Generator
) -> None:
    """Set the points between the corners; those at the edge have three neighbours."""
    known = heights[::half, ::half]
    padded = np.pad(known, 1)
    sums = padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
    counts = np.pad(np.ones(known.shape), 1)
    around = counts[:-2, 1:-1] + counts[2:, 1:-1] + counts[1:-1, :-2] + counts[1:-1, 2:]
    is_missing = np.indices(known.shape).sum(axis=0) % 2 == 1
    jitter = rng.uniform(-strength, strength, known.shape)
    heights[::half, ::half] = np.where(is_missing, sums / around + jitter, known)

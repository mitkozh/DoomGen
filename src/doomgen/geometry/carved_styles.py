"""Geometry choices that open only some of the space of areas."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Annotated, Any

import numpy as np
from numpy.typing import NDArray
from shapely import affinity
from shapely.geometry import Polygon
from shapely.ops import unary_union

from doomgen.algorithms import lsystems
from doomgen.algorithms.caves import (
    cellular_automaton,
    diffusion_limited_aggregation,
    drunkards_walk,
)
from doomgen.algorithms.contours import Raster
from doomgen.algorithms.midpoint_displacement import displace_midpoints
from doomgen.algorithms.noise import Noise, PerlinNoise
from doomgen.engine.limits import Length, Number, Share
from doomgen.geometry.base import Geometry
from doomgen.geometry.carving import CarvedGeometry
from doomgen.geometry.styles import GeometryStyle
from doomgen.shapes import Bounds, Region, polygonal, polygons
from doomgen.storage import Between, InvalidValue

MOST_SYMBOLS = 50_000


@dataclass(frozen=True)
class Carved(GeometryStyle, is_base=True):
    """Areas get only some of their space, all of which is connected.

    They stay open where they touch other areas and around those inside of them.
    """

    def create(self, bounds: Bounds | None, seed: int) -> Geometry:
        return CarvedGeometry(bounds, self.carve, seed)

    @abstractmethod
    def carve(self, outline: Region, rng: np.random.Generator) -> Region:
        """The space that is left; pieces of it are joined afterwards."""


@dataclass(frozen=True)
class CarvedCells(Carved, is_base=True):
    """Areas are open in some cells of a grid."""

    cell: Length = field(default=64, kw_only=True)
    """Width of the cells, which is that of the narrowest ways."""

    def carve(self, outline: Region, rng: np.random.Generator) -> Region:
        raster = Raster(outline, self.cell)
        space = raster.covers(outline)
        if not space.any():
            return outline
        middle = outline.representative_point()
        start = raster.closest((middle.x, middle.y), space)
        opened = self.open_cells(space, start, rng)
        return raster.above(opened.astype(float), 0.5)

    @abstractmethod
    def open_cells(
        self, space: NDArray[Any], start: tuple[int, int], rng: np.random.Generator
    ) -> NDArray[Any]:
        """Which of the cells in the space are open; the start is in its middle."""


@dataclass(frozen=True)
class CellularAutomaton(CarvedCells):
    """Open caves with round walls, from random rock that grows by the 4-5 rule."""

    walls: Share = 0.45
    """Share of rock at the start."""
    steps: Number = 5
    """How often the rule smooths the walls."""
    pillars: Number = 0
    """Steps before that in which rock also grows in the middle of open places."""

    def open_cells(
        self, space: NDArray[Any], start: tuple[int, int], rng: np.random.Generator
    ) -> NDArray[Any]:
        middle = np.zeros_like(space)
        middle[start] = True
        return cellular_automaton(
            space, self.walls, self.pillars, self.steps, rng, middle
        )


@dataclass(frozen=True)
class DrunkardsWalk(CarvedCells):
    """Winding tunnels and small caves that a random walk digs from the middle."""

    openness: Share = 0.4
    """Share of the cells to dig."""
    straight: Annotated[float, Between(0, 0.95)] = 0.25
    """How often it goes on in the same direction, for longer tunnels."""

    def open_cells(
        self, space: NDArray[Any], start: tuple[int, int], rng: np.random.Generator
    ) -> NDArray[Any]:
        count = max(1, round(self.openness * space.sum()))
        return drunkards_walk(space, start, count, self.straight, rng)


@dataclass(frozen=True)
class DiffusionLimitedAggregation(CarvedCells):
    """Tunnels that branch out from the middle like frost."""

    openness: Share = 0.3
    """Share of the cells to dig."""

    def open_cells(
        self, space: NDArray[Any], start: tuple[int, int], rng: np.random.Generator
    ) -> NDArray[Any]:
        count = max(1, round(self.openness * space.sum()))
        return diffusion_limited_aggregation(space, start, count, rng)


@dataclass(frozen=True)
class NoiseThreshold(Carved):
    """Smooth caves where noise is strongest."""

    noise: Noise = PerlinNoise()
    openness: Share = 0.6
    """Share of the space that is open."""
    detail: Length = 32
    """Distance between the points that are measured."""

    def carve(self, outline: Region, rng: np.random.Generator) -> Region:
        raster = Raster(outline, self.detail)
        inside = raster.covers(outline)
        if not inside.any():
            return outline
        values = self.noise.sample(raster.x, raster.y, rng)
        level = float(np.quantile(values[inside], 1 - self.openness))
        opened = raster.above(values, level).simplify(self.detail / 8)
        return polygonal(opened.intersection(outline))


@dataclass(frozen=True)
class MidpointDisplacement(Carved):
    """Rough walls that stay close to the outline, from fractal lines."""

    size: Length = 64
    """How far walls come in at most."""
    smoothness: Share = 0.5
    """How much weaker small bumps are than large ones; 0 is the roughest."""
    detail: Length = 48
    """Length of the shortest walls."""

    def carve(self, outline: Region, rng: np.random.Generator) -> Region:
        inner = polygonal(outline.buffer(-self.size / 2, join_style="mitre"))
        rough = [
            Polygon(
                self._roughen(part.exterior.coords, rng),
                [self._roughen(hole.coords, rng) for hole in part.interiors],
            ).buffer(0)
            for part in polygons(inner)
        ]
        return polygonal(unary_union(rough).intersection(outline))

    def _roughen(self, ring: Any, rng: np.random.Generator) -> list[Any]:
        points = [*ring]
        return [
            point
            for start, end in zip(points[:-1], points[1:], strict=True)
            for point in displace_midpoints(
                start, end, self.size / 2, self.smoothness, self.detail, rng
            )[:-1]
        ]


@dataclass(frozen=True)
class LSystem(Carved):
    """Branching tunnels, drawn by a turtle that follows a Lindenmayer system.

    Capitals but `X`, `Y` and `Z` draw a line, `f` moves without one, `+` and `-` turn
    left and right, `|` around, and `[` and `]` start and end a branch. The drawing
    gets as large as the area.
    """

    axiom: str = "X"
    rules: Mapping[str, tuple[str, ...]] = field(
        default_factory=lambda: {"X": ("F[+X]F[-X]+X", "F[-X]F[+X]-X"), "F": ("FF",)}
    )
    """What replaces each symbol; one of several is picked every time."""
    iterations: Annotated[int, Between(0, 12)] = 3
    angle: Annotated[float, Between(0, 360)] = 30
    """How far it turns, in degrees."""
    width: Length = 96
    """That of the tunnels."""

    def __post_init__(self) -> None:
        super().__post_init__()
        for symbol, replacements in self.rules.items():
            if len(symbol) != 1:
                raise InvalidValue(("rules", f"{symbol!r} is not a single symbol"))
            if not replacements:
                raise InvalidValue(("rules", f"{symbol!r} has no replacement"))
        try:
            text = self._write(np.random.default_rng(0))
        except ValueError as error:
            raise InvalidValue(("iterations", str(error))) from error
        if lsystems.draw(text, self.angle).is_empty:
            raise InvalidValue(("axiom", "leads to no line"))

    def carve(self, outline: Region, rng: np.random.Generator) -> Region:
        lines = lsystems.draw(self._write(rng), self.angle)
        left, bottom, right, top = lines.bounds
        west, south, east, north = outline.bounds
        shares = [
            (space - self.width) / size
            for space, size in (
                (east - west, right - left),
                (north - south, top - bottom),
            )
            if size > 1e-6
        ]
        scale = max(min(shares, default=1), 1e-3)
        drawing = affinity.affine_transform(
            lines,
            [
                *(scale, 0, 0, scale),
                (west + east - scale * (left + right)) / 2,
                (south + north - scale * (bottom + top)) / 2,
            ],
        )
        tunnels = drawing.buffer(self.width / 2, quad_segs=2)
        return polygonal(tunnels.intersection(outline))

    def _write(self, rng: np.random.Generator) -> str:
        return lsystems.rewrite(
            self.axiom, self.rules, self.iterations, rng, MOST_SYMBOLS
        )

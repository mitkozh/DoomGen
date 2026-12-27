"""Exits and switches."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

import numpy as np
import shapely
from shapely.geometry import Point as ShapelyPoint
from shapely.geometry import Polygon
from shapely.ops import nearest_points

from doomgen.algorithms.randomness import stable_rng
from doomgen.construction.areas import AreaConfig, Name, Point
from doomgen.construction.borders import Border
from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import Movement
from doomgen.construction.site import Site
from doomgen.defaults import (
    EXIT_TEXTURE,
    FIXTURE_SIZE,
    SWITCH_DEPTH,
    SWITCH_HEIGHT,
    SWITCH_TEXTURE,
)
from doomgen.engine.actions import Action, Activation, Trigger
from doomgen.engine.limits import FLAT_SIZE, PLAYER_RADIUS, Length
from doomgen.geometry.free_space import free_space
from doomgen.parts.base import Named, Part
from doomgen.placement.panels import find_panel
from doomgen.shapes import XY, Region, rect


@dataclass(frozen=True)
class Fixture(Named):
    """Takes a square out of an area and starts an action from around it."""

    area: Name
    at: Point | None = None
    """The middle; without one, the seed picks a spot with room to walk around."""
    near: Point | None = field(default=None, kw_only=True)
    """Without `at`, it goes to the closest spot to this one that has space."""
    size: Length = FIXTURE_SIZE
    action: Action = field(kw_only=True)
    trigger: Trigger = field(kw_only=True)
    texture: str = field(kw_only=True)

    def alternatives(self) -> Sequence[Sequence[Part]]:
        """The same at the closest spot with space."""
        return [[replace(self, at=None, near=self.at)]] if self.at else []

    @abstractmethod
    def config(self, area: AreaConfig) -> AreaConfig:
        """Settings of the square, given those of the area around it."""

    @property
    def default_name(self) -> str:
        return f"{self.area}-{type(self).__name__.lower()}"

    def connect(self, site: Site) -> None:
        if site.has_space(self, self.area) and (region := self.find_space(site)):
            config = self.config(site.plan.config(self.area))
            border = Border(self.action, self.trigger)
            site.inlay(self, self.name, self.area, region, config, border)

    def find_space(self, site: Site) -> Region | None:
        """The piece of the area that it takes; reports problems."""
        at = self.at
        if at is None and self.near:
            at = _closest_spot(site, self.area, self.near, self.size)
        return find_square(self, site, self.area, self.name, at, self.size)

    def check(self, site: FinishedSite, movement: Movement) -> None:
        for start in site.starts:
            if site.plan.layout.area_at(*start) == self.name:
                site.warn(self, "a player starts on it", "Move one of them.")


@dataclass(frozen=True)
class Exit(Fixture):
    """Ends the map when a player steps on it."""

    action: Action = field(default=Action("Exit_Normal"), kw_only=True)
    trigger: Trigger = field(default=Trigger(Activation.WALK), kw_only=True)
    texture: str = field(default=EXIT_TEXTURE, kw_only=True)

    def config(self, area: AreaConfig) -> AreaConfig:
        return mark_floor(area, self.texture)


@dataclass(frozen=True)
class Switch(Fixture):
    """Starts an action when a player uses it."""

    on_wall: bool = field(default=False, kw_only=True)
    """Whether it is flat on the closest wall instead of standing free."""
    trigger: Trigger = field(default=Trigger(Activation.USE), kw_only=True)
    texture: str = field(default=SWITCH_TEXTURE, kw_only=True)

    def find_space(self, site: Site) -> Region | None:
        if not self.on_wall:
            return super().find_space(site)
        panel = find_panel(
            site.plan.region(self.area),
            site.walls(self.area),
            self.size,
            SWITCH_DEPTH,
            self.at or self.near,
            stable_rng(site.seed, "fixture", self.name),
        )
        if panel is None:
            hint = "Make it smaller, or give the area Exact walls."
            site.error(self, f"no wall of {self.area!r} is long enough for it", hint)
        return panel

    def config(self, area: AreaConfig) -> AreaConfig:
        return AreaConfig(
            min(area.floor + SWITCH_HEIGHT, area.ceiling),
            area.ceiling,
            replace(area.style, lower_texture=self.texture),
        )


def mark_floor(area: AreaConfig, texture: str) -> AreaConfig:
    """Settings of a spot on the floor of an area."""
    style = replace(area.style, floor_texture=texture)
    return replace(area, style=style, special=0, is_secret=False)


def find_square(
    part: Part, site: Site, area: str, name: str, at: XY | None, size: Length
) -> Polygon | None:
    """A square in an area, at a random spot without `at`; reports problems."""
    spot = at or _find_spot(site, area, name, size)
    square = rect(*spot, size, size) if spot else None
    if square is None or not site.plan.region(area).covers(square):
        site.error(part, f"does not fit in {area!r}", "Move or shrink it.")
        return None
    return square


def _closest_spot(site: Site, area: str, near: XY, size: Length) -> XY | None:
    """The spot in an area closest to `near` on which a square fits."""
    clearance = size / 2 + 1  # Rounding a spot moves it by up to half a unit.
    free = free_space(site.plan.region(area), clearance, site.obstacles)
    if free.is_empty:
        return None
    spot, _ = nearest_points(free, ShapelyPoint(near))
    return round(spot.x), round(spot.y)


def _find_spot(site: Site, area: str, name: str, size: int) -> XY | None:
    """A random spot, on a whole tile of the floor texture if possible."""
    rng = stable_rng(site.seed, "fixture", name)
    obstacles = site.obstacles
    for margin in (2 * PLAYER_RADIUS, 0):
        clearance = size / 2 + margin + 1
        free = free_space(site.plan.region(area), clearance, obstacles)
        if spots := _tiles(free):
            return spots[int(rng.integers(len(spots)))]
        if not free.is_empty:
            spot = free.representative_point()
            return round(spot.x), round(spot.y)
    return None


def _tiles(free: Region) -> list[XY]:
    """The middle of every tile that lies in `free`."""
    if free.is_empty:
        return []
    left, bottom, right, top = (round(edge / FLAT_SIZE) for edge in free.bounds)
    x, y = np.meshgrid(np.arange(left - 1, right + 1), np.arange(bottom - 1, top + 1))
    middles = FLAT_SIZE * (np.column_stack([x.ravel(), y.ravel()]) + 0.5)
    inside = shapely.contains_xy(free, middles)
    return [(x, y) for x, y in middles[inside].tolist()]

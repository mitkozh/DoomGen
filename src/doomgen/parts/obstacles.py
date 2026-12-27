"""Things to walk around."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from shapely.geometry import Point

from doomgen.algorithms.randomness import stable_rng
from doomgen.construction.areas import AreaConfig, Name, Style, Tag
from doomgen.construction.site import Site
from doomgen.defaults import SPOT_SPACING
from doomgen.engine.limits import Count, Distance, Height
from doomgen.geometry.free_space import free_space
from doomgen.parts.base import Named, Part
from doomgen.parts.inlays import add_pieces
from doomgen.placement.obstacles import (
    ObstacleKind,
    ObstaclePlacementError,
    ObstacleScatter,
)
from doomgen.shapes import XY, Region
from doomgen.storage import InvalidValue


@dataclass(frozen=True)
class Obstacles(Named):
    """Spreads boxes or pillars over an area, with room to walk between them.

    Their `kinds` are those of `make_footprint`. They stay clear of the things
    that have a fixed place. The first one is an area called like the part with `/1`,
    and so on.
    """

    area: Name
    count: Count
    height: Height | None = None
    """Above the floor of the area; they reach the ceiling without it."""
    footprint: XY = (64, 64)
    kinds: tuple[ObstacleKind, ...] = ("box",)
    spacing: Distance = SPOT_SPACING
    rotate: bool = False
    style: Style | None = None
    """That of the area by default."""
    tag: Tag = 0

    def __post_init__(self) -> None:
        super().__post_init__()
        if not self.kinds:
            raise InvalidValue(("kinds", "needs at least one"))

    @property
    def default_name(self) -> str:
        return f"{self.area}-obstacle"

    def alternatives(self) -> Sequence[Sequence[Part]]:
        """Fewer of them, or none."""
        half = self.count // 2
        return [[replace(self, count=half)], []] if half else [[]]

    def shape(self, site: Site) -> None:
        site.group(self, self.name)

    def split(self, site: Site) -> None:
        if not site.has_space(self, self.area):
            return
        scatter = ObstacleScatter(self.footprint, self.kinds, self.spacing, self.rotate)
        region = site.plan.region(self.area)
        try:
            obstacles = scatter.place(
                region,
                self.count,
                stable_rng(site.seed, "obstacles", self.area, self.count),
                _occupied_spots(site, region, scatter.clearance),
            )
        except ObstaclePlacementError:
            hint = "Use fewer or smaller ones."
            site.error(self, "no way to place them without blocking the area", hint)
            return
        if len(obstacles) < self.count:
            site.warn(self, f"found room for only {len(obstacles)} of {self.count}")
        config = self._config(site.plan.config(self.area))
        add_pieces(self, site, self.area, obstacles, config)

    def _config(self, area: AreaConfig) -> AreaConfig:
        top = area.ceiling
        if self.height is not None:
            top = min(top, area.floor + self.height)
        return AreaConfig(top, area.ceiling, self.style or area.style, tag=self.tag)


def _occupied_spots(site: Site, region: Region, clearance: float) -> list[XY]:
    """Places of the things in `region` that players can get to."""
    floor = free_space(region, clearance)
    spots = [(thing.x, thing.y) for thing in site.things]
    return [spot for spot in spots if floor.covers(Point(spot))]

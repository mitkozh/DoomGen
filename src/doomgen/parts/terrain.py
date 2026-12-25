"""Uneven floors."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Annotated

import numpy as np
from shapely.ops import unary_union

from doomgen.algorithms.contours import Raster
from doomgen.algorithms.noise import Noise, PerlinNoise
from doomgen.algorithms.randomness import stable_rng
from doomgen.construction.areas import Name
from doomgen.construction.site import Site
from doomgen.engine.limits import MAX_STEP_HEIGHT, Length
from doomgen.parts.base import Named
from doomgen.shapes import Region, polygonal, snap
from doomgen.storage import AtLeast, Between

LEDGE = 32
"""How wide every step is at least, so that players can walk up."""


@dataclass(frozen=True)
class Terrain(Named):
    """Hills in an area, with steps that players can walk up.

    The floor stays as it is next to other areas. The first step is an area called
    like the terrain with `/1`, and so on. The name of the terrain stands for all of
    them.
    """

    area: Name
    noise: Noise = PerlinNoise()
    levels: Annotated[int, AtLeast(2)] = 5
    """How many heights there are; each takes about the same space."""
    rise: Annotated[int, Between(1, MAX_STEP_HEIGHT)] = 8
    """Height of a step."""
    detail: Length = field(default=32, kw_only=True)
    """Distance between the points that are measured."""

    @property
    def default_name(self) -> str:
        return f"{self.area}-terrain"

    @property
    def areas(self) -> tuple[str, ...]:
        """The area and the group of all steps, for things that go anywhere."""
        return self.area, self.name or self.default_name

    def shape(self, site: Site) -> None:
        site.group(self, self.name)

    def split(self, site: Site) -> None:
        if not site.has_space(self, self.area):
            return
        region = site.plan.region(self.area)
        around = [
            site.plan.layout.shared_boundary(self.area, other)
            for other in site.plan.layout.neighbours(self.area)
        ]
        flat = unary_union(around).buffer(LEDGE)
        below = self.area
        for level, hill in enumerate(self._hills(site.seed, region), 1):
            hill = _keep_wide(polygonal(hill.difference(flat)))
            if hill.is_empty:
                break
            name = f"{self.name}/{level}"
            site.join_group(self.name, name)
            config = site.plan.config(below)
            floor = config.floor + self.rise
            if not site.inlay(self, name, below, hill, replace(config, floor=floor)):
                break
            flat = polygonal(region.difference(hill)).buffer(LEDGE)
            below = name

    def _hills(self, seed: int, region: Region) -> list[Region]:
        """The space above each level, from the lowest one to the highest."""
        raster = Raster(region, self.detail)
        rng = stable_rng(seed, "terrain", self.name)
        values = self.noise.sample(raster.x, raster.y, rng)
        inside = raster.covers(region)
        measured = values[inside] if inside.any() else values
        shares = np.arange(1, self.levels) / self.levels
        return [
            polygonal(raster.above(values, float(level)).intersection(region))
            for level in np.quantile(measured, shares)
        ]


def _keep_wide(hill: Region) -> Region:
    """The parts of a hill that are at least as wide as a step."""
    inner = hill.buffer(-LEDGE / 2, join_style="mitre")
    wide = inner.buffer(LEDGE / 2, join_style="mitre").intersection(hill)
    return snap(wide.simplify(1), min_area=LEDGE**2)

"""The look of many areas at once."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from functools import cached_property, partial
from typing import TypeVar

import numpy as np
from numpy.typing import NDArray

from doomgen.algorithms.clusters import k_means
from doomgen.algorithms.randomness import stable_rng
from doomgen.construction.areas import AreaConfig, Color, Names, Style, names_in
from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import Movement
from doomgen.construction.site import Finish, Site
from doomgen.engine.limits import Count, LightLevel
from doomgen.parts.base import Part
from doomgen.problems import did_you_mean
from doomgen.shapes import Region
from doomgen.storage import InvalidValue

T = TypeVar("T")


@dataclass(frozen=True)
class Theme(Part):
    """Picks textures and light for areas and passages that have the default ones.

    `TECH_BASE`, `HELL` and `CAVES` are ready to use.
    """

    floors: tuple[str, ...] = ()
    ceilings: tuple[str, ...] = ()
    walls: tuple[str, ...] = ()
    light: tuple[LightLevel, ...] = ()
    light_colors: tuple[Color, ...] = ()
    areas: Names = ()
    """Without any, it is for all but the pieces of other areas, which look like these."""

    def shape(self, site: Site) -> None:
        def restyle(
            name: str, _: Region, config: AreaConfig, plain: Collection[Style]
        ) -> AreaConfig:
            return self.restyle(site.seed, name, config, plain)

        site.finishes.append(Finish(restyle, names_in(self.areas)))

    def check(self, site: FinishedSite, movement: Movement) -> None:
        known = [*site.plan.areas, *site.groups]
        for name in names_in(self.areas):
            if name not in known:
                hint = did_you_mean(name, known)
                site.warn(self, f"there is no area {name!r}", hint)

    def restyle(
        self, seed: int, name: str, config: AreaConfig, plain: Collection[Style]
    ) -> AreaConfig:
        """Settings for an area, given those that it has without the theme."""
        pick = partial(_pick, stable_rng(seed, "theme", name))
        options = {
            "floor_texture": self.floors,
            "ceiling_texture": self.ceilings,
            "wall_texture": self.walls,
            "light_level": self.light,
            "light_color": self.light_colors,
        }
        changes = {
            setting: pick(
                choices,
                getattr(config.style, setting),
                {getattr(style, setting) for style in plain},
            )
            for setting, choices in options.items()
        }
        return replace(config, style=replace(config.style, **changes))


@dataclass(frozen=True)
class ThemeRegions(Part):
    """Gives neighbouring rooms the same look, which changes across the map.

    Every region has one of the themes, with a single texture for all floors, walls
    and ceilings. Only the light is different in each room.
    """

    themes: tuple[Theme, ...]
    """Taken in turns; what `areas` they have does not matter."""
    count: Count | None = None
    """How many regions there are, by default as many as themes."""

    def __post_init__(self) -> None:
        super().__post_init__()
        if not self.themes:
            raise InvalidValue(("themes", "needs at least one"))

    def shape(self, site: Site) -> None:
        site.finishes.append(Finish(_Regions(self, site).restyle, ()))


class _Regions:
    """The middle of every region, found once all areas are known."""

    def __init__(self, part: ThemeRegions, site: Site):
        self._part = part
        self._site = site

    def restyle(
        self, name: str, region: Region, config: AreaConfig, plain: Collection[Style]
    ) -> AreaConfig:
        middle = region.centroid
        distances = np.hypot(*(self._centers - (middle.x, middle.y)).T)
        number = int(distances.argmin())
        theme = self._part.themes[number % len(self._part.themes)]
        light = Theme(light=theme.light, light_colors=theme.light_colors)
        textures = replace(theme, light=(), light_colors=())
        config = textures.restyle(self._site.seed, f"region {number}", config, plain)
        return light.restyle(self._site.seed, name, config, plain)

    @cached_property
    def _centers(self) -> NDArray[np.float64]:
        """The means of the groups that k-means finds for all rooms."""
        middles = [area.outline.centroid for area in self._site.areas]
        points = np.array([(point.x, point.y) for point in middles])
        count = min(self._part.count or len(self._part.themes), len(points))
        rng = stable_rng(self._site.seed, "regions", count)
        return k_means(points, count, rng)


def _pick(
    rng: np.random.Generator, choices: Sequence[T], value: T, plain: Collection[T]
) -> T:
    """One of the choices in place of a plain value."""
    number = rng.random()
    if value not in plain or not choices:
        return value
    return choices[int(number * len(choices))]


TECH_BASE = Theme(
    floors=("FLOOR0_1", "FLOOR5_2", "FLOOR5_1", "FLAT14"),
    ceilings=("CEIL3_6", "CEIL5_1", "TLITE6_4"),
    walls=("STARTAN2", "STARG3", "TEKWALL1", "COMPSPAN"),
    light=(144, 176, 208),
)
HELL = Theme(
    floors=("FLOOR7_2", "FLAT5_6", "RROCK09"),
    ceilings=("FLOOR6_2", "RROCK03"),
    walls=("MARBLE1", "MARBGRAY", "SKINMET1", "SP_HOT1"),
    light=(128, 144, 176),
)
CAVES = Theme(
    floors=("RROCK16", "RROCK19", "FLOOR7_1"),
    ceilings=("RROCK04", "RROCK10"),
    walls=("ROCK1", "ROCK3", "ASHWALL4", "TANROCK4"),
    light=(128, 152, 176),
)

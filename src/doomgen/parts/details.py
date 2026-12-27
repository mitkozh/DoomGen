"""What makes rooms more than plain boxes."""

from __future__ import annotations

import math
from abc import abstractmethod
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field, replace
from itertools import pairwise

from shapely.geometry import Point as ShapelyPoint
from shapely.geometry import Polygon
from shapely.ops import unary_union

from doomgen.algorithms.randomness import stable_rng
from doomgen.construction.areas import AreaConfig, Name, Point, Style
from doomgen.construction.site import Site
from doomgen.defaults import (
    BALCONY_DEPTH,
    BALCONY_HEIGHT,
    BALCONY_LENGTH,
    BALCONY_TEXTURE,
    DETAIL_MARGIN,
    STEP_DEPTH,
    STEP_TEXTURE,
)
from doomgen.engine.limits import (
    MAX_STEP_HEIGHT,
    PLAYER_HEIGHT,
    PLAYER_RADIUS,
    Distance,
    Height,
    Length,
)
from doomgen.geometry.insets import inset
from doomgen.geometry.stairs import step_heights
from doomgen.parts.base import Named, Part
from doomgen.parts.inlays import add_pieces
from doomgen.placement.panels import cut_panel, find_panel
from doomgen.shapes import polygonal, rect


@dataclass(frozen=True)
class Detail(Named, is_base=True):
    """Something in a room that takes what other parts leave of its space."""

    area: Name
    style: Style | None = field(default=None, kw_only=True)
    """That of the area by default."""

    @property
    def is_decoration(self) -> bool:
        return True

    @property
    def default_name(self) -> str:
        return f"{self.area}-{type(self).__name__.lower()}"

    def split(self, site: Site) -> None:
        if site.has_space(self, self.area) and not self.build(site):
            site.error(self, "found no space", self.hint)

    def alternatives(self) -> Sequence[Sequence[Part]]:
        return [[]]

    @property
    def hint(self) -> str:
        """What helps if there is no space for it."""
        return "Use a smaller margin, or move the things in the middle."

    @abstractmethod
    def build(self, site: Site) -> bool:
        """Put it in the room; False if there is no space for it."""


@dataclass(frozen=True)
class Inset(Detail):
    """Raises or lowers the middle of a room, its ceiling or both.

    It can be a stage, a pit, a lamp, or a skylight with the texture `F_SKY1`.
    """

    floor: Height = 0
    """How much higher its floor is than that of the area."""
    ceiling: Height = 0
    """How much higher its ceiling is."""
    margin: Distance = field(default=DETAIL_MARGIN, kw_only=True)
    """How far it is from the walls."""

    def build(self, site: Site) -> bool:
        outline = inset(site.plan.region(self.area), self.margin)
        if outline is None or outline.buffer(-PLAYER_RADIUS).is_empty:
            return False
        if self.floor and any(
            outline.boundary.intersects(taken) for taken in site.obstacles
        ):
            return False
        config = site.plan.config(self.area)
        config = replace(
            config,
            floor=config.floor + self.floor,
            ceiling=config.ceiling + self.ceiling,
            style=self.style or config.style,
        )
        return site.inlay(self, self.name, self.area, outline, config)


@dataclass(frozen=True)
class Columns(Detail):
    """Puts a pillar at every corner of the middle of a room.

    There is none where a thing is in the way. The first one is an area called like
    the part with `/1`, and so on.
    """

    size: Length = 32
    margin: Distance = field(default=DETAIL_MARGIN, kw_only=True)
    """How far it is from the walls."""

    def shape(self, site: Site) -> None:
        site.group(self, self.name)

    def build(self, site: Site) -> bool:
        area = site.plan.config(self.area)
        config = AreaConfig(area.ceiling, area.ceiling, self.style or area.style)
        outlines = [*self._outlines(site)]
        add_pieces(self, site, self.area, outlines, config)
        return bool(outlines)

    def _outlines(self, site: Site) -> Iterator[Polygon]:
        middle = inset(site.plan.region(self.area), self.margin + self.size / 2)
        if middle is None:
            return
        corners = [*map(ShapelyPoint, middle.exterior.coords)]
        shortest = min(start.distance(end) for start, end in pairwise(corners))
        if shortest < 2 * self.size + 2 * PLAYER_RADIUS:
            return
        for corner in corners[1:]:
            outline = rect(round(corner.x), round(corner.y), self.size, self.size)
            around = outline.buffer(2 * PLAYER_RADIUS)
            if not any(around.intersects(taken) for taken in site.obstacles):
                yield outline


@dataclass(frozen=True)
class Balcony(Detail):
    """Raises the floor along a wall of a room, with steps that lead up.

    Players can jump down everywhere. The first step is an area called like the part
    with `/1`, and so on. Without a `style`, there is metal at the front.
    """

    height: Length = BALCONY_HEIGHT
    """Above the floor of the area."""
    length: Length = BALCONY_LENGTH
    """Along the wall, without the steps."""
    depth: Length = BALCONY_DEPTH
    near: Point | None = field(default=None, kw_only=True)
    """It goes to the closest wall with space; without it, the seed picks one."""

    @property
    def hint(self) -> str:
        return "Make it smaller, or give the room longer walls."

    def build(self, site: Site) -> bool:
        area = site.plan.config(self.area)
        if area.floor + self.height + PLAYER_HEIGHT > area.ceiling:
            return False
        count = math.ceil(self.height / MAX_STEP_HEIGHT) - 1
        width = self.length + count * STEP_DEPTH
        panel = self._find_panel(site, width)
        if panel is None:
            return False
        steps = replace(area.style, lower_texture=STEP_TEXTURE)
        balcony = self.style or replace(area.style, lower_texture=BALCONY_TEXTURE)
        top = area.floor + self.height
        names = [
            *(f"{self.name}/{number}" for number in range(1, count + 1)),
            self.name,
        ]
        floors = [*step_heights(area.floor, top, count), top]
        outlines = cut_panel(panel, [STEP_DEPTH] * count)
        styles = [*(steps for _ in range(count)), balcony]
        for name, floor, outline, style in zip(
            names, floors, outlines, styles, strict=True
        ):
            piece = replace(area, floor=floor, style=style)
            site.inlay(self, name, self.area, outline, piece)
        return True

    def _find_panel(self, site: Site, width: int) -> Polygon | None:
        """A place along a wall that is in nobody's way."""
        region = site.plan.region(self.area)
        walls = site.walls(self.area)
        taken = [region.boundary.difference(walls.buffer(1)), *site.obstacles]
        around = unary_union(taken).buffer(2 * PLAYER_RADIUS, join_style="mitre")
        space = polygonal(region.difference(around))
        rng = stable_rng(site.seed, "balcony", self.area)
        return find_panel(space, walls, width, self.depth, self.near, rng)

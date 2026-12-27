"""What makes rooms more than plain boxes."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from itertools import pairwise

from shapely.geometry import Point, Polygon

from doomgen.construction.areas import AreaConfig, Name, Style
from doomgen.construction.site import Site
from doomgen.defaults import DETAIL_MARGIN
from doomgen.engine.limits import PLAYER_RADIUS, Distance, Height, Length
from doomgen.geometry.insets import inset
from doomgen.parts.base import Named
from doomgen.parts.inlays import add_pieces
from doomgen.shapes import rect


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
        corners = [*map(Point, middle.exterior.coords)]
        shortest = min(start.distance(end) for start, end in pairwise(corners))
        if shortest < 2 * self.size + 2 * PLAYER_RADIUS:
            return
        for corner in corners[1:]:
            outline = rect(round(corner.x), round(corner.y), self.size, self.size)
            around = outline.buffer(2 * PLAYER_RADIUS)
            if not any(around.intersects(taken) for taken in site.obstacles):
                yield outline

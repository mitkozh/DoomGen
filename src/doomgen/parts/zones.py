"""Places that start an action when players come by."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from shapely.geometry import LineString, MultiPolygon, Polygon

from doomgen.construction.areas import LineFields, Name, Point, Style, Tag
from doomgen.construction.borders import Border
from doomgen.construction.site import Site
from doomgen.engine.actions import Action, Activation, Trigger
from doomgen.parts.base import Named
from doomgen.parts.inlays import settle
from doomgen.shapes import overlap

STRIP_WIDTH = 4


@dataclass(frozen=True)
class Zone(Named):
    """Starts an action whenever a player enters or leaves a piece of an area.

    Conditions such as `Held` can refer to its name, or to that of the area if it is
    the whole one.
    """

    area: Name
    outline: Polygon | MultiPolygon | None = None
    """The whole area by default."""
    enter: Action | None = None
    leave: Action | None = None
    style: Style | None = None
    """That of the area by default."""
    tag: Tag | None = None
    """That of the area by default."""

    @property
    def default_name(self) -> str:
        return f"{self.area}-zone"

    def split(self, site: Site) -> None:
        if not site.has_space(self, self.area):
            return
        config = site.plan.config(self.area)
        config = replace(
            config,
            style=self.style or config.style,
            tag=config.tag if self.tag is None else self.tag,
        )
        name = settle(self, site, self.area, self.outline, config)
        if name is None:
            return
        if name != self.area:
            site.expect_walk(self, self.area, name)
        middle = site.plan.region(name).representative_point()
        for kind, action in (("SecActEnter", self.enter), ("SecActExit", self.leave)):
            if action:
                site.place(self, kind, middle.x, middle.y, action=action)


@dataclass(frozen=True)
class Tripwire(Named):
    """An invisible line in an area that starts an action when players cross it."""

    area: Name
    start: Point
    end: Point
    action: Action = field(kw_only=True)
    trigger: Trigger = field(default=Trigger(Activation.WALK), kw_only=True)
    line_id: Tag = field(default=0, kw_only=True)
    """By which scripts and other lines find it."""
    extra: LineFields = field(default_factory=dict, kw_only=True)
    """Fields of text maps (UDMF) for the line."""

    @property
    def default_name(self) -> str:
        return f"{self.area}-tripwire"

    def split(self, site: Site) -> None:
        if not site.has_space(self, self.area):
            return
        room = site.plan.region(self.area)
        line = LineString([self.start, self.end])
        strips = [
            overlap(room, line.buffer(side * STRIP_WIDTH, single_sided=True))
            for side in (1, -1)
        ]
        if any(strip.is_empty for strip in strips):
            site.error(self, f"is outside of {self.area!r}")
            return
        config = site.plan.config(self.area)
        names = f"{self.name}/left", f"{self.name}/right"
        border = Border(self.action, self.trigger, self.line_id, self.extra)
        for name, strip in zip(names, strips, strict=True):
            if not site.inlay(self, name, self.area, strip, config):
                return
        # Cutting the second strip out has joined it to the first one already.
        site.plan.disconnect(*names)
        site.connect(self, *names, border)

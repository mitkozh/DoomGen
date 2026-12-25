"""Walls that differ from the others around an area."""

from __future__ import annotations

from dataclasses import dataclass, field

from shapely.ops import unary_union

from doomgen.algorithms.randomness import stable_rng
from doomgen.construction.areas import LineFields, Name, Point, Tag
from doomgen.construction.borders import WallBorder
from doomgen.construction.plan import Panel
from doomgen.construction.site import Site
from doomgen.defaults import FIXTURE_SIZE
from doomgen.engine.actions import AT_LOAD, Action, Activation, Trigger
from doomgen.engine.limits import Length
from doomgen.engine.specials import LinedefFlags
from doomgen.parts.base import Named
from doomgen.placement.panels import find_stretches


@dataclass(frozen=True)
class Wall(Named):
    """A piece of a wall with a texture or an action of its own.

    Slanted walls are not divided, so there it is the whole wall.
    """

    area: Name
    near: Point | None = None
    """It is as close to this point as possible; without one, the seed picks."""
    width: Length = FIXTURE_SIZE
    texture: str | None = None
    """That of the area by default."""
    action: Action | None = field(default=None, kw_only=True)
    trigger: Trigger = field(default=Trigger(Activation.USE), kw_only=True)
    line_id: Tag = field(default=0, kw_only=True)
    """By which scripts and other lines find it."""
    flags: LinedefFlags = field(default=LinedefFlags.NONE, kw_only=True)
    extra: LineFields = field(default_factory=dict, kw_only=True)
    """Fields of text maps (UDMF) for the line."""

    @property
    def default_name(self) -> str:
        return f"{self.area}-{type(self).__name__.lower()}"

    def populate(self, site: Site) -> None:
        if not site.has_space(self, self.area):
            return
        rng = stable_rng(site.seed, "wall", self.name)
        taken = [panel.line for panel in site.plan.panels if panel.area == self.area]
        walls = site.walls(self.area).difference(unary_union(taken))
        line = next(find_stretches(walls, self.width, self.near, rng), None)
        if line is None:
            hint = "Make it smaller, or give the area Exact walls."
            site.error(self, f"no free wall of {self.area!r} is long enough", hint)
            return
        border = WallBorder(
            self.action,
            self.trigger,
            self.line_id,
            self.extra,
            self.flags,
            self.texture,
        )
        site.plan.panels.append(Panel(self, self.area, line, border))


@dataclass(frozen=True)
class Mirror(Wall):
    """A wall in which players see themselves."""

    action: Action | None = field(default=Action("Line_Mirror"), kw_only=True)
    trigger: Trigger = field(default=AT_LOAD, kw_only=True)


@dataclass(frozen=True)
class Horizon(Wall):
    """A wall at which floor and ceiling seem to go on without an end."""

    action: Action | None = field(default=Action("Line_Horizon"), kw_only=True)
    trigger: Trigger = field(default=AT_LOAD, kw_only=True)

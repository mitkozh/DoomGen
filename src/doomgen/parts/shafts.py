"""Ways between storeys that are above each other."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from doomgen.construction.areas import AreaConfig, Point, Style
from doomgen.construction.borders import Border
from doomgen.construction.portals import Portal
from doomgen.construction.site import Site
from doomgen.defaults import LIFT_FLOOR_TEXTURE, LIFT_TEXTURE, SHAFT_SIZE
from doomgen.engine.actions import Action, Activation, Trigger
from doomgen.engine.engines import Engine
from doomgen.engine.limits import Length
from doomgen.parts.fixtures import find_square
from doomgen.parts.passages import Passage, check_size
from doomgen.shapes import XY


@dataclass(frozen=True)
class Shaft(Passage):
    """A hole in the floor of `end`, through which players fall into `start`.

    Both areas lie beside each other on the plan. In the game, `end` is above
    `start`, so that both spots are the same place. The seed picks those that are not
    given. Only GZDoom has this.
    """

    start_at: Point | None = None
    end_at: Point | None = None
    size: Length = SHAFT_SIZE

    @property
    def top(self) -> str:
        """Name of the hole; the space below it has that of the shaft."""
        return f"{self.name}/top"

    def join(self, site: Site) -> None:
        if site.engine is not Engine.GZDOOM:
            site.error(self, "only GZDoom has storeys above each other")
            return
        lower, upper = site.plan.config(self.start), site.plan.config(self.end)
        if upper.floor < lower.ceiling:
            message = f"{self.end!r} is not above {self.start!r}"
            hint = f"Raise its floor to {lower.ceiling} or more."
            site.error(self, message, hint)
            return
        below = find_square(self, site, self.start, self.name, self.start_at, self.size)
        above = find_square(self, site, self.end, self.top, self.end_at, self.size)
        if below is None or above is None:
            return
        check_size(self, site, below)
        base = self.base(lower, upper)
        base = replace(base, tag=self.name, special=0, is_secret=False)
        hole = replace(upper, tag=self.top, special=0, is_secret=False)
        call, board = self.borders()
        if site.inlay(self, self.name, self.start, below, base, call) and site.inlay(
            self, self.top, self.end, above, hole, board
        ):
            (x, y), (end_x, end_y) = below.centroid.coords[0], above.centroid.coords[0]
            shift: XY = end_x - x, end_y - y
            site.closets.append(Portal(self, self.name, self.top, shift))
            site.add_way(self, self.name, self.top)
            site.add_way(self, self.top, self.name)
            self.expect(site)

    def base(self, lower: AreaConfig, upper: AreaConfig) -> AreaConfig:
        """The space between both floors."""
        return replace(lower, ceiling=upper.floor)

    def borders(self) -> tuple[Border | None, Border | None]:
        """The lines around the shaft below and above."""
        return None, None

    def expect(self, site: Site) -> None:
        """State how players have to get through."""
        site.expect_walk(self, self.end, self.top)
        site.expect_walk(self, self.name, self.start)


@dataclass(frozen=True)
class Elevator(Shaft):
    """Carries players from one storey to another and waits at the top."""

    style: Style = Style(floor_texture=LIFT_FLOOR_TEXTURE, wall_texture=LIFT_TEXTURE)
    action: Action = field(default=Action("Plat_DownWaitUpStayLip"), kw_only=True)
    trigger: Trigger = field(
        default=Trigger(Activation.USE, repeats=True), kw_only=True
    )
    """How players call it from below."""
    boarding: Trigger = field(
        default=Trigger(Activation.WALK, repeats=True, for_monsters=True), kw_only=True
    )
    """How it starts from above."""

    def base(self, lower: AreaConfig, upper: AreaConfig) -> AreaConfig:
        """The platform, which fills the space between both floors."""
        floor = upper.floor
        return replace(lower, floor=floor, ceiling=floor, style=self.style)

    def borders(self) -> tuple[Border, Border]:
        action = self.action.with_tag(self.name)
        return Border(action, self.trigger), Border(action, self.boarding)

    def expect(self, site: Site) -> None:
        site.expect_walk(self, self.start, self.name, two_way=True)
        site.expect_walk(self, self.top, self.end, two_way=True)

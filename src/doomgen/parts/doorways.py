"""Ways through the wall between two areas that touch."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from doomgen.construction.areas import AreaConfig, Style
from doomgen.construction.borders import Border, DoorBorder, WindowBorder
from doomgen.construction.conditions import Condition
from doomgen.construction.movers import Travels
from doomgen.construction.site import Site
from doomgen.defaults import (
    DOOR_DEPTH,
    DOOR_TEXTURE,
    JAMB_TEXTURE,
    LIFT_DEPTH,
    LIFT_FLOOR_TEXTURE,
    LIFT_TEXTURE,
    LOCK_TEXTURES,
    SILL_TEXTURE,
    WINDOW_HEIGHT,
    WINDOW_SILL,
)
from doomgen.engine.actions import BY_HAND, Action, Activation, Trigger
from doomgen.engine.limits import Height, Length
from doomgen.engine.locks import lock_number
from doomgen.parts.passages import Connector, check_size


@dataclass(frozen=True)
class Doorway(Connector):
    """Puts a frame between two touching areas."""

    style: Style = Style(wall_texture=DOOR_TEXTURE)
    depth: Length = field(default=DOOR_DEPTH, kw_only=True)

    def join(self, site: Site) -> None:
        region = site.doorway(self.start, self.end, self.width, self.depth)
        if region is None:
            site.error(self, "the areas do not touch", "Use a Corridor or Stairs.")
            return
        config = self.frame(site.plan.config(self.start), site.plan.config(self.end))
        if site.claim(self, self.name, region, config, "overwrite"):
            site.divide(self.start, self.name, self.end)
            self.open(site)

    def frame(self, start: AreaConfig, end: AreaConfig) -> AreaConfig:
        """Settings of the space between two areas."""
        return self.config(
            max(start.floor, end.floor),
            min(start.ceiling, end.ceiling),
        )

    def open(self, site: Site) -> None:
        """Link both areas through the space."""
        site.link(self, self.start, self.name, self.end)


@dataclass(frozen=True)
class Window(Doorway):
    """Puts a hole into the wall between two touching areas.

    Players and monsters see and shoot through it but cannot pass.
    """

    style: Style = Style(floor_texture=SILL_TEXTURE)
    sill: Height = field(default=WINDOW_SILL, kw_only=True)
    """Height of the wall below, from the higher floor."""
    height: Height = field(default=WINDOW_HEIGHT, kw_only=True)
    bars: str | None = field(default=None, kw_only=True)
    """Texture of bars in the hole, such as `MIDGRATE`."""

    def frame(self, start: AreaConfig, end: AreaConfig) -> AreaConfig:
        floor = max(start.floor, end.floor) + self.sill
        top = min(start.ceiling, end.ceiling, floor + self.height)
        return self.config(floor, top)

    def open(self, site: Site) -> None:
        if site.plan.config(self.name).is_closed:
            site.error(self, "has no opening", "Lower the sill or raise the ceilings.")
        for area in (self.start, self.end):
            site.connect(self, area, self.name, WindowBorder(texture=self.bars))


@dataclass(frozen=True)
class Door(Doorway):
    """Puts a door between two touching areas, which is closed at the start.

    Without an `action`, a `Switch` or a script has to open it by its `tag`.
    """

    action: Action | None = field(default=Action("Door_Raise"), kw_only=True)
    trigger: Trigger = field(default=BY_HAND, kw_only=True)
    jambs: str = field(default=JAMB_TEXTURE, kw_only=True)
    """Texture of the walls beside the door, which stay in place."""
    lock: str | int | None = field(default=None, kw_only=True)
    """A `Lock` name or number; the door shows its color in the default style."""
    needs: tuple[Condition, ...] = field(default=(), kw_only=True)
    """When a script opens it, such as `Held`; an action for its tag by default."""

    def join(self, site: Site) -> None:
        if self.action is None and not self.tag:
            hint = "Give it an action, or a tag for a switch."
            site.error(self, "nothing opens it", hint)
            return
        try:
            self._opening()
        except ValueError as error:
            site.error(self, str(error))
        else:
            super().join(site)

    def frame(self, start: AreaConfig, end: AreaConfig) -> AreaConfig:
        floor = max(start.floor, end.floor)
        config = self.config(floor, floor if self.floor is None else self.floor)
        face = self.style.wall_texture
        if self.lock is not None and self.style == Door.style:
            face = LOCK_TEXTURES.get(lock_number(self.lock), face)
        style = replace(
            self.style,
            wall_texture=self.jambs,
            upper_texture=self.style.upper_texture or face,
            lower_texture=self.style.lower_texture or face,
        )
        return replace(config, style=style)

    def open(self, site: Site) -> None:
        action = self._opening()
        for area in (self.start, self.end):
            site.connect(self, area, self.name, DoorBorder(action, self.trigger))
        site.expect_walk(self, self.start, self.name, self.end)
        if self.needs:
            site.move(
                self, self.name, Travels("Ceiling", "Raise", "Lowest"), self.needs
            )
        elif not action:
            site.await_motion(self, self.name)

    def _opening(self) -> Action | None:
        """The action, with the lock if there is one."""
        if self.lock is None:
            return self.action
        if self.action is None:
            raise ValueError("a lock needs an action that opens the door")
        return self.action.with_lock(lock_number(self.lock))


@dataclass(frozen=True)
class Lift(Doorway):
    """Puts a lift between two touching areas with floors at different heights.

    It waits at the top. Without an `action`, scripts have to move it by its tag.
    """

    style: Style = Style(floor_texture=LIFT_FLOOR_TEXTURE, wall_texture=LIFT_TEXTURE)
    depth: Length = field(default=LIFT_DEPTH, kw_only=True)
    action: Action | None = field(
        default=Action("Plat_DownWaitUpStayLip"), kw_only=True
    )
    trigger: Trigger = field(
        default=Trigger(Activation.USE, repeats=True), kw_only=True
    )
    """How players call it from below."""
    boarding: Trigger = field(
        default=Trigger(Activation.WALK, repeats=True, for_monsters=True), kw_only=True
    )
    """How it starts from above."""

    def join(self, site: Site) -> None:
        start, end = site.plan.config(self.start), site.plan.config(self.end)
        if start.floor == end.floor:
            site.error(self, "both floors are at the same height", "Use an Opening.")
        else:
            super().join(site)

    def frame(self, start: AreaConfig, end: AreaConfig) -> AreaConfig:
        return self.config(
            max(start.floor, end.floor),
            max(start.ceiling, end.ceiling),
        )

    def open(self, site: Site) -> None:
        lower, upper = sorted(
            (self.start, self.end), key=lambda name: site.plan.config(name).floor
        )
        for area, trigger in ((lower, self.trigger), (upper, self.boarding)):
            site.connect(self, area, self.name, Border(self.action, trigger))
            site.expect_walk(self, area, self.name, two_way=True)
        if not self.action and self.tag:
            site.await_motion(self, self.name)
        check_size(self, site, site.plan.region(self.name))

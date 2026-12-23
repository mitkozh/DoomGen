"""The lines around areas, with one class for each kind of border."""

from __future__ import annotations

from dataclasses import dataclass, field

from doomgen.construction.areas import AreaConfig, LineFields, Tag, select_fields
from doomgen.engine.actions import BY_HAND, Action, Trigger
from doomgen.engine.specials import LinedefFlags
from doomgen.wad.mapdata import DoomMapData, Linedef


@dataclass(frozen=True)
class Space:
    """An area next to a border; `sector` is an index."""

    name: str
    sector: int
    config: AreaConfig


@dataclass(frozen=True)
class LineSettings:
    """What every line can have, whatever is behind it."""

    action: Action | None = None
    trigger: Trigger = BY_HAND
    line_id: Tag = 0
    extra: LineFields = field(default_factory=dict)
    flags: LinedefFlags = LinedefFlags.NONE


@dataclass(frozen=True)
class Border(LineSettings):
    """An open line between two areas.

    Its action starts from the first area, which the front of the line faces, and
    is meant for the second one.
    """

    @property
    def is_walkable(self) -> bool:
        """Whether players get across, unless its flags or fields stop them."""
        return True

    @property
    def has_front(self) -> bool:
        """Whether it matters which side of the line is the front."""
        return self.action is not None

    def middle_texture(self, space: Space) -> str:
        return space.config.style.middle_texture or "-"

    def upper_texture(self, space: Space, beyond: Space) -> str:
        """What `space` sees of a lower ceiling beyond the line."""
        return space.config.style.upper_texture or space.config.style.wall_texture

    def lower_texture(self, space: Space, beyond: Space) -> str:
        """What `space` sees of a higher floor beyond the line."""
        return beyond.config.style.lower_texture or beyond.config.style.wall_texture

    def write(
        self, data: DoomMapData, start: int, end: int, front: Space, back: Space
    ) -> Linedef:
        """Add the line between two vertices; `front` is on the right.

        Its action and id are added when their numbers are known.
        """
        index = data.add_linedef(
            start,
            end,
            self._add_side(data, front, back),
            self._add_side(data, back, front),
            LinedefFlags.TWO_SIDED | self.flags,
        )
        return data.linedefs[index]

    def _add_side(self, data: DoomMapData, space: Space, beyond: Space) -> int:
        """Add the side seen from `space`.

        It always has an upper and a lower texture, as scripts can move floors
        and ceilings.
        """
        return data.add_sidedef(
            space.sector,
            upper_texture=self.upper_texture(space, beyond),
            middle_texture=self.middle_texture(space),
            lower_texture=self.lower_texture(space, beyond),
            extra=space.config.fields("sidedef") | select_fields(self.extra, "sidedef"),
        )


@dataclass(frozen=True)
class WindowBorder(Border):
    """A line to look through, with bars if there is a `texture`."""

    texture: str | None = None
    is_blocking: bool = True

    @property
    def is_walkable(self) -> bool:
        return not self.is_blocking

    def middle_texture(self, space: Space) -> str:
        return self.texture or super().middle_texture(space)

    def lower_texture(self, space: Space, beyond: Space) -> str:
        """The wall below a window is that of the area it is seen from."""
        return beyond.config.style.lower_texture or space.config.style.wall_texture

    def write(
        self, data: DoomMapData, start: int, end: int, front: Space, back: Space
    ) -> Linedef:
        line = super().write(data, start, end, front, back)
        if self.is_blocking:
            line.flags |= LinedefFlags.BLOCKING
        return line


@dataclass(frozen=True)
class DoorBorder(Border):
    """A line between an area and a door, which is the second area."""

    @property
    def has_front(self) -> bool:
        return True

    def upper_texture(self, space: Space, beyond: Space) -> str:
        if beyond.config.is_closed:
            return super().upper_texture(beyond, space)
        return super().upper_texture(space, beyond)


@dataclass(frozen=True)
class WallBorder(LineSettings):
    """A line with nothing behind it, by default with the texture of the area."""

    texture: str | None = None

    def write(self, data: DoomMapData, start: int, end: int, space: Space) -> Linedef:
        """Add the line between two vertices; `space` is on the right."""
        side = data.add_sidedef(
            space.sector,
            middle_texture=self.texture or space.config.style.wall_texture,
            extra=space.config.fields("sidedef") | select_fields(self.extra, "sidedef"),
        )
        flags = LinedefFlags.BLOCKING | self.flags
        index = data.add_linedef(start, end, side, flags=flags)
        return data.linedefs[index]

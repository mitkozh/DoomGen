"""What a finished map consists of, independent of the map format."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, TypeAlias, TypeVar

from doomgen.defaults import (
    CEILING_HEIGHT,
    CEILING_TEXTURE,
    FLOOR_TEXTURE,
    LIGHT_LEVEL,
    WALL_TEXTURE,
)
from doomgen.engine.things import ALL_SKILLS
from doomgen.wad.formats import DOOM, MapFormat

T = TypeVar("T")
Fields: TypeAlias = Mapping[str, Any]
"""Fields that only text maps have, by their name there."""


@dataclass(frozen=True, slots=True)
class Vertex:
    """A corner; only text maps can have decimals and `extra` fields."""

    x: float
    y: float
    extra: Fields = field(default_factory=dict, hash=False)
    """Such as `zfloor`, the height of the floor at this corner of a triangle."""


@dataclass(slots=True)
class Sector:
    floor_height: int
    ceiling_height: int
    floor_texture: str
    ceiling_texture: str
    light_level: int
    special: int
    tag: int
    extra: Fields = field(default_factory=dict)

    @property
    def is_closed(self) -> bool:
        """Whether the ceiling lies on the floor, as in doors."""
        return self.ceiling_height <= self.floor_height


@dataclass(slots=True)
class Sidedef:
    """One side of a line; `sector` is an index."""

    sector: int
    upper_texture: str
    middle_texture: str
    lower_texture: str
    x_offset: int
    y_offset: int
    extra: Fields = field(default_factory=dict)


@dataclass(slots=True)
class Linedef:
    """A line; vertices and sides are indices, and -1 is a missing side."""

    start_vertex: int
    end_vertex: int
    front_sidedef: int
    back_sidedef: int
    flags: int
    special: int
    tag: int
    args: tuple[int, ...]
    extra: Fields = field(default_factory=dict)


@dataclass(slots=True)
class Thing:
    """A thing; Doom format has no `tid`, `height`, `special` and `args`."""

    x: float
    y: float
    type: int
    angle: int
    flags: int
    tid: int
    height: float
    special: int
    args: tuple[int, ...]
    extra: Fields = field(default_factory=dict)


class DoomMapData:
    """The contents of a map before they are written to a WAD."""

    def __init__(self, name: str = "MAP01", format: MapFormat = DOOM):
        self.name = name
        self.format = format
        self.vertices: list[Vertex] = []
        self.linedefs: list[Linedef] = []
        self.sidedefs: list[Sidedef] = []
        self.sectors: list[Sector] = []
        self.things: list[Thing] = []
        self.scripts: str | None = None
        self.behavior: bytes | None = None
        """The compiled scripts."""
        self.dialogue: bytes | None = None
        """What characters say, which only text maps can have."""

        self._vertex_index: dict[Vertex, int] = {}

    def set_vertices(self, vertices: Iterable[Vertex]) -> None:
        """Replace all vertices; new lines can use the same ones."""
        self.vertices = list(vertices)
        self._vertex_index = {
            vertex: index for index, vertex in enumerate(self.vertices)
        }

    def add_vertex(self, x: float, y: float) -> int:
        """Add a vertex on whole units, reusing an existing one if present."""
        vertex = Vertex(int(round(x)), int(round(y)))
        if vertex not in self._vertex_index:
            self._vertex_index[vertex] = _append(self.vertices, vertex)
        return self._vertex_index[vertex]

    def add_sector(
        self,
        floor_height: int = 0,
        ceiling_height: int = CEILING_HEIGHT,
        floor_texture: str = FLOOR_TEXTURE,
        ceiling_texture: str = CEILING_TEXTURE,
        light_level: int = LIGHT_LEVEL,
        special: int = 0,
        tag: int = 0,
        extra: Fields | None = None,
    ) -> int:
        """Add a sector and return its index."""
        sector = Sector(
            floor_height,
            ceiling_height,
            floor_texture,
            ceiling_texture,
            light_level,
            special,
            tag,
            extra or {},
        )
        return _append(self.sectors, sector)

    def add_sidedef(
        self,
        sector: int,
        upper_texture: str = "-",
        middle_texture: str = WALL_TEXTURE,
        lower_texture: str = "-",
        x_offset: int = 0,
        y_offset: int = 0,
        extra: Fields | None = None,
    ) -> int:
        """Add a sidedef and return its index."""
        sidedef = Sidedef(
            sector,
            upper_texture,
            middle_texture,
            lower_texture,
            x_offset,
            y_offset,
            extra or {},
        )
        return _append(self.sidedefs, sidedef)

    def add_linedef(
        self,
        start_vertex: int,
        end_vertex: int,
        front_sidedef: int,
        back_sidedef: int = -1,
        flags: int = 1,
        special: int = 0,
        tag: int = 0,
        args: Iterable[int] | None = None,
    ) -> int:
        """Add a linedef and return its index."""
        linedef = Linedef(
            start_vertex,
            end_vertex,
            front_sidedef,
            back_sidedef,
            flags,
            special,
            tag,
            tuple(args or ()),
        )
        return _append(self.linedefs, linedef)

    def add_thing(
        self,
        x: float,
        y: float,
        thing_type: int,
        angle: int = 0,
        flags: int = ALL_SKILLS,
        tid: int = 0,
        height: int = 0,
        special: int = 0,
        args: Iterable[int] | None = None,
        extra: Fields | None = None,
    ) -> int:
        """Add a thing and return its index."""
        thing = Thing(
            int(round(x)),
            int(round(y)),
            thing_type,
            angle,
            flags,
            tid,
            height,
            special,
            tuple(args or ()),
            extra or {},
        )
        return _append(self.things, thing)


def _append(items: list[T], item: T) -> int:
    """Add an item and return its index."""
    items.append(item)
    return len(items) - 1

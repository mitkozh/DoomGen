"""The floor plan of a map: named areas, their space and how they connect."""

from __future__ import annotations

import itertools
from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from typing import Any

from shapely.geometry import LineString, MultiLineString, Point

from doomgen.construction.areas import AreaConfig, select_fields
from doomgen.construction.borders import Border, WallBorder
from doomgen.geometry.arrangement import AreaMode, Edge
from doomgen.geometry.layout import PolygonLayout
from doomgen.problems import Owner
from doomgen.shapes import Bounds, Region
from doomgen.wad.formats.text import BLOCKS_PLAYERS, LINE_FLAG_KEYS

TOLERANCE = 0.5
"""How far from a wall something still counts as on it."""


@dataclass(frozen=True)
class Connection:
    """A border between two areas that is open, such as a door or a window."""

    owner: Owner
    start: str
    end: str
    border: Border

    def moved(self, area: str, other: str) -> Connection:
        """The same border with `other` in place of `area`."""
        start, end = (
            other if name == area else name for name in (self.start, self.end)
        )
        return replace(self, start=start, end=end)


@dataclass(frozen=True)
class Panel:
    """A straight piece of the wall of an area that differs from the rest."""

    owner: Owner
    area: str
    line: LineString
    border: WallBorder


class FloorPlan:
    """Areas that can be looked up by name."""

    def __init__(self, bounds: Bounds | None = None):
        self.layout = PolygonLayout(bounds)
        self._areas: dict[str, AreaConfig] = {}
        self._connections: dict[frozenset[str], Connection] = {}
        self.panels: list[Panel] = []

    def __contains__(self, name: str) -> bool:
        return name in self._areas

    @property
    def areas(self) -> Mapping[str, AreaConfig]:
        """Settings of all areas by name."""
        return self._areas

    @property
    def connections(self) -> Mapping[frozenset[str], Connection]:
        """All connections by the pair of areas that they join."""
        return self._connections

    @property
    def borders(self) -> list[Connection | Panel]:
        """All lines with settings of their own."""
        return [*self._connections.values(), *self.panels]

    def config(self, name: str) -> AreaConfig:
        return self._areas[name]

    def configure(self, name: str, config: AreaConfig) -> None:
        """Replace the settings of an area."""
        self._areas[name] = config

    def region(self, name: str) -> Region:
        """The space that is left of an area, which may be empty."""
        return self.layout.region(name)

    def edges(self) -> list[Edge]:
        """The borders of all areas, which also end where a panel does."""
        return [piece for edge in self.layout.edges() for piece in self._cut(edge)]

    def wall(self, area: str, line: LineString) -> WallBorder:
        """What a piece of the wall of an area is like."""
        middle = line.interpolate(0.5, normalized=True)
        for panel in self.panels:
            if panel.area == area and panel.line.distance(middle) < TOLERANCE:
                return panel.border
        return WallBorder()

    def _cut(self, edge: Edge) -> list[Edge]:
        """The pieces of an edge between the ends of panels on it."""
        line = edge.line
        ends = [
            line.project(end)
            for panel in self.panels
            if panel.area in (edge.front, edge.back)
            for end in map(Point, panel.line.coords)
            if line.distance(end) < TOLERANCE
        ]
        cuts = sorted({end for end in ends if 1 <= end <= line.length - 1})
        stops = [line.interpolate(cut) for cut in cuts]
        corners = [
            line.coords[0],
            *((round(stop.x), round(stop.y)) for stop in stops),
            line.coords[-1],
        ]
        pieces = map(LineString, itertools.pairwise(corners))
        return [replace(edge, line=piece) for piece in pieces]

    def border(self, start: str, end: str) -> LineString | MultiLineString:
        """Shared edge of two areas, empty if they do not touch."""
        return self.layout.shared_boundary(start, end)

    def add_area(
        self,
        name: str,
        region: Region,
        config: AreaConfig,
        mode: AreaMode = "claim_void",
    ) -> None:
        self._areas[name] = config
        self.layout.add(name, region, mode)

    def connect(self, connection: Connection) -> None:
        """Open the walls between two areas, unless they are open already."""
        pair = frozenset((connection.start, connection.end))
        self._connections.setdefault(pair, connection)

    def line_fields(self, connection: Connection) -> dict[str, Any]:
        """What only text maps store about the lines between two areas."""
        return {
            **self.config(connection.end).fields("linedef"),
            **self.config(connection.start).fields("linedef"),
            **select_fields(connection.border.extra, "linedef"),
        }

    def has_line_key(self, connection: Connection, keys: Collection[str]) -> bool:
        """Whether text maps set one of these keys for the lines between two areas."""
        fields = self.line_fields(connection)
        bits = connection.border.flags
        flags = {key for bit, (key,) in LINE_FLAG_KEYS.items() if bits & bit}
        return any(key in flags or fields.get(key) for key in keys)

    @property
    def blocked(self) -> set[frozenset[str]]:
        """The pairs of areas whose connection has a line that stops players."""
        return {
            pair
            for pair, connection in self._connections.items()
            if self.has_line_key(connection, BLOCKS_PLAYERS)
        }

    def disconnect(self, start: str, end: str) -> None:
        self._connections.pop(frozenset((start, end)), None)

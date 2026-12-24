"""Turning a site into the sectors, lines and things of a map."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from shapely.geometry import LineString

from doomgen.construction.alignment import align_walls
from doomgen.construction.areas import AreaConfig, select_fields
from doomgen.construction.borders import LineSettings, Space
from doomgen.construction.finished import FinishedSite
from doomgen.construction.statements import PlacedThing
from doomgen.engine.actions import IdKind
from doomgen.geometry.arrangement import Edge
from doomgen.wad.mapdata import DoomMapData, Linedef, Sector


@dataclass(frozen=True)
class Assembly:
    """Finished map data, with the sectors and lines of every area."""

    data: DoomMapData
    sector_indices: Mapping[str, int]
    """Positions in `data.sectors` by the name of the area."""

    def sector(self, name: str) -> Sector:
        """Sector of an area or passage."""
        return self.data.sectors[self.sector_indices[name]]

    def lines(self, start: str, end: str) -> list[Linedef]:
        """Lines between two areas or passages, if their walls are open."""
        pair = {self.sector_indices[start], self.sector_indices[end]}
        sides = self.data.sidedefs
        return [
            line
            for line in self.data.linedefs
            if line.back_sidedef >= 0
            and pair
            == {sides[line.front_sidedef].sector, sides[line.back_sidedef].sector}
        ]


class MapAssembler:
    """Writes areas as sectors, the edges around them as lines, and all things."""

    def __init__(self, site: FinishedSite):
        self._site = site
        self._data = DoomMapData(site.name, site.format)

    def assemble(self) -> Assembly:
        edges = self._site.plan.edges()
        used = {area for edge in edges for area in (edge.front, edge.back)}
        spaces = {
            name: Space(name, self._add_sector(config), config)
            for name, config in self._site.plan.areas.items()
            if name in used
        }
        lines = [line for edge in edges for line in self._add_edge(edge, spaces)]
        align_walls(self._data, lines)
        for thing in self._site.things:
            self._add_thing(thing)
        sectors = {name: space.sector for name, space in spaces.items()}
        for closet in self._site.closets:
            closet.write(self._data, self._site, sectors)
        if not self._site.scripts.is_empty:
            self._data.scripts = self._site.script_source
            self._data.behavior = self._site.compile_scripts()
        return Assembly(self._data, sectors)

    def _add_sector(self, config: AreaConfig) -> int:
        return self._data.add_sector(
            config.floor,
            config.ceiling,
            config.style.floor_texture,
            config.style.ceiling_texture,
            config.style.light_level,
            config.type,
            self._site.numbers[IdKind.SECTOR][config.tag],
            config.fields("sector"),
        )

    def _add_edge(self, edge: Edge, spaces: Mapping[str, Space]) -> list[Linedef]:
        """Add the lines of an edge, or none if it is shorter than a map unit."""
        corners = [(round(x), round(y)) for x, y in edge.line.coords]
        if corners[0] == corners[1]:
            return []
        start, end = (self._data.add_vertex(*corner) for corner in corners)
        front = spaces[edge.front]
        if edge.back is None:
            return [self._add_wall(start, end, front, edge.line)]

        back = spaces[edge.back]
        connection = self._site.plan.connections.get(frozenset((front.name, back.name)))
        if connection is None:
            return [
                self._add_wall(start, end, front, edge.line),
                self._add_wall(end, start, back, edge.line),
            ]
        border = connection.border
        if border.has_front and connection.start == back.name:
            start, end, front, back = end, start, back, front
        line = border.write(self._data, start, end, front, back)
        self._set_action(line, border)
        line.extra = self._site.plan.line_fields(connection)
        return [line]

    def _add_wall(
        self, start: int, end: int, space: Space, place: LineString
    ) -> Linedef:
        border = self._site.plan.wall(space.name, place)
        line = border.write(self._data, start, end, space)
        self._set_action(line, border)
        line.extra = {
            **space.config.fields("linedef"),
            **select_fields(border.extra, "linedef"),
        }
        return line

    def _set_action(self, line: Linedef, border: LineSettings) -> None:
        line.tag = self._site.numbers[IdKind.LINE][border.line_id]
        if border.action:
            action = self._site.number_action(border.action)
            self._data.format.set_action(line, action, border.trigger)

    def _add_thing(self, thing: PlacedThing) -> None:
        action = self._site.number_action(thing.action) if thing.action else None
        ids = self._site.numbers[IdKind.THING]
        self._data.add_thing(
            thing.x,
            thing.y,
            thing.number,
            thing.angle,
            thing.flags,
            ids[thing.tid] + thing.tid_offset,
            thing.height,
            action.number if action else 0,
            action.numbers if action else tuple(ids[value] for value in thing.args),
            thing.extra,
        )

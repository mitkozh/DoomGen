"""The map under construction, shared by all of its parts."""

from __future__ import annotations

import itertools
from collections.abc import Callable, Collection, Sequence
from dataclasses import replace
from typing import NamedTuple, TypeAlias, Unpack

import networkx as nx

from doomgen.construction.areas import AreaConfig, Style
from doomgen.construction.borders import Border
from doomgen.construction.conditions import Condition
from doomgen.construction.fitting import Fitter
from doomgen.construction.formats import FORMATS, needs_tag
from doomgen.construction.motions import Motion
from doomgen.construction.movement import Movement
from doomgen.construction.plan import Connection, FloorPlan
from doomgen.construction.state import SiteState
from doomgen.construction.statements import (
    AreaMotion,
    PlacedThing,
    Reservation,
    ThingOptions,
    Walk,
    Way,
)
from doomgen.defaults import DOOR_DEPTH
from doomgen.engine.decorate import Actor
from doomgen.engine.engines import Engine
from doomgen.geometry.arrangement import AreaMode
from doomgen.geometry.routing import CorridorRoute
from doomgen.geometry.styles import Exact, GeometryStyle
from doomgen.problems import Owner, UnknownName
from doomgen.scripts.acs import ACSBuilder
from doomgen.shapes import Bounds, Region
from doomgen.tools.acc import LIBRARY
from doomgen.wad.formats import MapFormat
from doomgen.wad.info import MapInfo
from doomgen.wad.resources import Resources

Restyle: TypeAlias = Callable[[str, Region, AreaConfig, Collection[Style]], AreaConfig]
"""Gives the settings for an area with a name, a place and settings.

It leaves out what differs from all of the styles, as somebody picked that.
"""


class Finish(NamedTuple):
    """What changes the look of areas."""

    restyle: Restyle
    names: tuple[str, ...]
    """Areas and groups; all areas and passages without any."""


class Site(SiteState):
    """Where parts claim space, look around and report problems."""

    def __init__(
        self,
        bounds: Bounds | None = None,
        geometry: GeometryStyle | None = None,
        seed: int = 0,
        format: MapFormat | None = None,
        resources: Resources | None = None,
        engine: Engine = Engine.VIZDOOM,
        info: MapInfo | None = None,
        name: str = "MAP01",
    ):
        """Without `bounds`, there is a margin around all areas."""
        super().__init__(
            FloorPlan(bounds),
            name,
            seed,
            engine,
            info,
            resources or Resources(),
            format,
            scripts=ACSBuilder().add_include(LIBRARY),
        )
        self.finishes: list[Finish] = []
        self._rest: list[tuple[Owner, tuple[str, ...]]] = []
        self._fitter = Fitter(geometry or Exact(), bounds, seed)
        self._movement: tuple[tuple[int, int], Movement] | None = None

    @property
    def movement(self) -> Movement:
        """Where players can go right now.

        It is for parts that place things, when all areas have their final shape.
        """
        helpful = sum(thing.helps_players for thing in self.things)
        version = helpful, len(self.plan.panels)
        if self._movement is None or self._movement[0] != version:
            self._movement = version, Movement(self)
        return self._movement[1]

    def reserve(
        self,
        part: Owner,
        name: str,
        outline: Region,
        config: AreaConfig,
        geometry: GeometryStyle | None = None,
        mode: AreaMode = "overwrite",
        must_reach: bool = True,
    ) -> None:
        """Ask for an area; its walls are fitted once all areas are known."""
        if self._take_name(part, name):
            style = geometry or self._fitter.style
            self.areas.append(
                Reservation(part, name, outline, config, style, mode, must_reach)
            )

    def group(self, part: Owner, name: str, areas: Sequence[str] = ()) -> None:
        """Let parts name several areas together."""
        if self._is_free(part, name):
            self.groups[name] = [*areas]

    def join_group(self, name: str, area: str) -> None:
        """Add an area to a group, and create the group if there is none."""
        self.groups.setdefault(name, []).append(area)

    def cut(self, outline: Region) -> None:
        """Take space away from all areas."""
        self._fitter.cuts.append(outline)

    def claim(
        self,
        part: Owner,
        name: str,
        region: Region,
        config: AreaConfig,
        mode: AreaMode = "claim_void",
    ) -> bool:
        """Take exactly `region` right away; False if the name is in use."""
        if not self._take_name(part, name):
            return False
        self.plan.add_area(name, region, self._finish(name, region, config), mode)
        return True

    def inlay(
        self,
        part: Owner,
        name: str,
        area: str,
        region: Region,
        config: AreaConfig,
        border: Border | None = None,
    ) -> bool:
        """Turn a piece of an area into one of its own; False if the name is in use.

        There is only the `border` between them, and players get in and out of the
        piece wherever they did before.
        """
        links = [link for pair, link in self.plan.connections.items() if area in pair]
        if not self._take_name(part, name):
            return False
        config = self._finish(name, region, config, inside=self.plan.config(area))
        self.plan.add_area(name, region, config, "overwrite")
        self.connect(part, area, name, border)
        neighbours = self.plan.layout.neighbours(name)
        for link in links:
            other = link.end if link.start == area else link.start
            if other in neighbours:
                self.plan.connect(link.moved(area, name))
                self.ways += [
                    way.moved(area, name)
                    for way in self.ways
                    if {way.start, way.end} == {area, other}
                ]
                if not self.plan.layout.are_touching(area, other):
                    self.divide(area, name, other)
        if config.tag and config.tag == self.plan.config(area).tag:
            self.motions += [
                replace(motion, area=name)
                for motion in self.motions
                if motion.area == area
            ]
        return True

    def connect(
        self,
        part: Owner,
        start: str,
        end: str,
        border: Border | None = None,
        needs: tuple[Condition, ...] = (),
    ) -> None:
        """Open the walls between two areas, for players who meet the `needs`."""
        border = self._with_tag(border or Border(), end)
        self.plan.connect(Connection(part, start, end, border))
        if border.is_walkable:
            self.ways.append(Way(part, start, end, needs))
            self.ways.append(Way(part, end, start, needs))

    def link(
        self,
        part: Owner,
        *areas: str,
        border: Border | None = None,
        two_way: bool = False,
    ) -> None:
        """Connect areas that players have to be able to walk through in this order.

        A one-way walk may include drops.
        """
        for start, end in itertools.pairwise(areas):
            self.connect(part, start, end, border)
        self.expect_walk(part, *areas, two_way=two_way)

    def open_rest(self, part: Owner, areas: tuple[str, ...]) -> None:
        """Link touching areas once all other passages are known; all without names."""
        self._rest.append((part, areas))

    def expect_walk(self, part: Owner, *areas: str, two_way: bool = False) -> None:
        """State that players have to be able to walk through connected areas."""
        self.walks.append(Walk(part, areas, two_way))

    def add_way(
        self, part: Owner, start: str, end: str, needs: tuple[Condition, ...] = ()
    ) -> None:
        """State that players get from one area to another, wherever they are."""
        self.ways.append(Way(part, start, end, needs, ignores_height=True))

    def divide(self, start: str, space: str, end: str) -> None:
        """Close the border between two areas and lead earlier walks through `space`."""
        self.plan.disconnect(start, end)
        self.ways = [
            way
            for way in self.ways
            if way.ignores_height or {way.start, way.end} != {start, end}
        ]
        self.walks = [walk.via(start, space, end) for walk in self.walks]

    def move(
        self, part: Owner, area: str, how: Motion, needs: tuple[Condition, ...] = ()
    ) -> None:
        """State that an area moves once all `needs` are met."""
        self.motions.append(AreaMotion(part, area, how, needs))

    def await_motion(self, part: Owner, area: str) -> None:
        """State that an action for its tag has to move an area."""
        self.waiting[area] = part

    def place(
        self,
        part: Owner,
        kind: str | int,
        x: float,
        y: float,
        *,
        in_row: bool = False,
        **options: Unpack[ThingOptions],
    ) -> None:
        """Add a thing; reports unknown kinds.

        Things `in_row` get ids one after the other, starting at their `tid`.
        """
        number = self.find_number(part, kind)
        if number is None:
            return
        actor = self.resources.things.actor(number)
        thing = PlacedThing(part, number, actor, x, y, **options)
        if in_row:
            thing = replace(thing, tid_offset=self.rows[thing.tid])
            self.rows[thing.tid] += 1
        self.things.append(thing)

    def find_number(self, part: Owner, kind: str | int) -> int | None:
        """The editor number for a kind of thing; reports those without one."""
        try:
            return self.resources.things.number(kind)
        except UnknownName as error:
            self.error(part, error.message, error.hint)
            return None

    def find_actor(self, part: Owner, kind: str | int) -> Actor | None:
        """What scripts create for a kind of thing; reports unknown ones."""
        try:
            return self.resources.things.find(kind)
        except UnknownName as error:
            self.error(part, error.message, error.hint)
            return None

    def route(self, start: str, end: str, width: float) -> CorridorRoute | None:
        """Corridor between two areas, or None if there is no way through."""
        return self._fitter.route(self.plan.layout, start, end, width)

    def doorway(
        self, start: str, end: str, width: float, depth: float = DOOR_DEPTH
    ) -> Region | None:
        """Door region between two areas, or None if they do not touch."""
        return self._fitter.doorway(self.plan.layout, start, end, width, depth)

    def _with_tag(self, border: Border, area: str) -> Border:
        """The border with the tag of the area behind it, for engines that need one.

        Unlike ZDoom, they take a missing tag for that of all areas without one.
        """
        if self.engine.limits is None or not border.action:
            return border
        format = self.chosen_format or FORMATS[self.engine][0]
        if not needs_tag(format, border.action, border.trigger):
            return border
        config = self.plan.config(area)
        self.plan.configure(area, replace(config, tag=config.tag or area))
        action = border.action.with_tag(config.tag or area)
        return replace(border, action=action)

    def _take_name(self, part: Owner, name: str) -> bool:
        if not self._is_free(part, name):
            return False
        self.owners[name] = part
        return True

    def _is_free(self, part: Owner, name: str) -> bool:
        if name in self.owners or name in self.groups:
            self.error(part, f"the name {name!r} is already used", "Pick another name.")
            return False
        return True

    def fit_areas(self) -> None:
        """Turn the reservations into walls."""
        for area, region in self._fitter.fit(self.areas):
            config = self._finish(area.name, region, area.config)
            self.plan.add_area(area.name, region, config, area.mode)
        for outline in self._fitter.cuts:
            self.plan.layout.set_void(outline)

    def _finish(
        self,
        name: str,
        region: Region,
        config: AreaConfig,
        inside: AreaConfig | None = None,
    ) -> AreaConfig:
        """The settings with all finishes for an area.

        Pieces `inside` of another area look like it unless a finish names them.
        """
        plain = [Style(), *([inside.style] if inside else [])]
        for restyle, names in self.finishes:
            is_named = any(name in self.groups.get(one, [one]) for one in names)
            if is_named or not (names or inside):
                config = restyle(name, region, config, plain)
        return config

    def join_rest(self) -> None:
        """Link the touching areas that `open_rest` is for."""
        for part, names in self._rest:
            self._join(part, names or [area.name for area in self.areas])

    def _join(self, part: Owner, names: Sequence[str]) -> None:
        """Link touching areas that have no passage between them."""
        links = nx.Graph(tuple(pair) for pair in self.plan.connections)
        links.add_nodes_from(names)
        passages = set(links) - {area.name for area in self.areas}
        for start, end in self.plan.layout.touching_pairs():
            if {start, end} <= set(names) and not (
                links.has_edge(start, end) or passages & {*links[start]} & {*links[end]}
            ):
                self.connect(part, start, end)

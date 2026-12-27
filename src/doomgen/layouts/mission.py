"""Rooms that are linked the way you say, also with locked doors."""

from __future__ import annotations

import itertools
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field, replace

import networkx as nx
import numpy as np

from doomgen.algorithms.randomness import stable_rng
from doomgen.construction.areas import Point, Style
from doomgen.construction.conditions import Held
from doomgen.defaults import CEILING_HEIGHT, FIXTURE_SIZE, PASSAGE_WIDTH, PLATE_TEXTURE
from doomgen.engine.actions import Action
from doomgen.engine.limits import MAX_STEP_HEIGHT, Count, Length, Number
from doomgen.layouts.heights import climb
from doomgen.layouts.links import Link, RewriteRule, grow
from doomgen.parts.area import Area
from doomgen.parts.base import Part
from doomgen.parts.corridors import AutoPassage
from doomgen.parts.doorways import Door
from doomgen.parts.fixtures import Switch
from doomgen.parts.keys import Key
from doomgen.parts.zones import Zone
from doomgen.shapes import XY, rect

Cell = tuple[int, int]


@dataclass(frozen=True)
class MissionGraph(Part):
    """Rooms that are linked as told, on spots that the seed picks.

    Linked rooms are next to each other as far as possible. The others get a
    longer corridor. With `rules`, the links are only the start of a larger mission.
    """

    links: tuple[Link, ...]
    rules: tuple[RewriteRule, ...] = field(default=(), kw_only=True)
    """A graph grammar, such as `MISSION_RULES`."""
    steps: Number = field(default=0, kw_only=True)
    """How many rules are used, one after the other."""
    cell: Length = field(default=384, kw_only=True)
    """Width and height of a room."""
    gap: Length = field(default=2 * PASSAGE_WIDTH, kw_only=True)
    """Between rooms, with space for corridors."""
    width: Length = field(default=PASSAGE_WIDTH, kw_only=True)
    """Of doors and corridors."""
    height: Length = field(default=CEILING_HEIGHT, kw_only=True)
    climb: Number = field(default=0, kw_only=True)
    """How much higher or lower a room can be than the one before it."""
    at: Point = (0, 0)
    """The middle of the first room."""
    tries: Count = field(default=200, kw_only=True)
    """How many ways to place the rooms are compared."""
    style: Style = field(default=Style(), kw_only=True)

    @property
    def rooms(self) -> tuple[str, ...]:
        """The names of all rooms in the links, in their order."""
        return tuple(dict.fromkeys(name for link in self.links for name in link.rooms))

    def expand(self, seed: int) -> Sequence[Part]:
        rng = stable_rng(seed, "mission", *self.rooms)
        if self.steps:
            links = grow(self.links, self.rules, self.steps, rng)
            return [replace(self, links=links, rules=(), steps=0)]
        cells = self._place(rng)
        distance = self.cell + self.gap
        centers = {
            name: (self.at[0] + x * distance, self.at[1] + y * distance)
            for name, (x, y) in cells.items()
        }
        ways = [(link.start, link.end) for link in self.links]
        floors = climb(self.rooms, ways, self.climb, rng)
        rooms = [
            Area(
                name,
                rect(*center, self.cell, self.cell),
                floors[name],
                floors[name] + self.height,
                self.style,
            )
            for name, center in centers.items()
        ]
        by_length = sorted(self.links, key=lambda link: _length(link, cells))
        corridors = {
            link: AutoPassage(
                link.start, link.end, self.width, self.style, name=link.name
            )
            for link in by_length
        }
        corners = {name: self._corners(center) for name, center in centers.items()}
        doors = [
            part
            for link, corridor in corridors.items()
            for part in self._close(link, self._door(corridor, floors), corners)
        ]
        return [*rooms, *corridors.values(), *doors, *self._keys()]

    def _place(self, rng: np.random.Generator) -> dict[str, Cell]:
        """The best of several random ways to put the rooms on a grid."""
        graph = nx.Graph()
        graph.add_nodes_from(self.rooms)
        graph.add_edges_from((link.start, link.end) for link in self.links)
        best: dict[str, Cell] = {}
        shortest = 0
        for _ in range(self.tries):
            cells = _place_once(graph, rng)
            length = sum(_length(link, cells) for link in self.links)
            if not best or length < shortest:
                best, shortest = cells, length
            if shortest == len(self.links):
                break
        return best

    def _corners(self, center: XY) -> Iterator[XY]:
        """Spots beside the corridors, for switches and plates."""
        side = (self.cell - FIXTURE_SIZE) / 2 - PASSAGE_WIDTH / 4
        turns = itertools.cycle(((-1, 1), (1, 1), (1, -1), (-1, -1)))
        return ((center[0] + x * side, center[1] + y * side) for x, y in turns)

    def _door(self, corridor: AutoPassage, floors: dict[str, int]) -> Door:
        rise = abs(floors[corridor.start] - floors[corridor.end])
        return Door(*corridor.door_ends(rise <= MAX_STEP_HEIGHT), self.width)

    def _close(
        self, link: Link, door: Door, corners: dict[str, Iterator[XY]]
    ) -> Iterator[Part]:
        """The door of a link and what opens it."""
        remote = replace(door, action=None, tag=link.name)
        if link.lock:
            yield replace(door, lock=link.lock)
        elif link.switch:
            action = Action("Door_Open", tag=link.name)
            name = f"{link.name}-switch"
            yield remote
            corner = next(corners[link.switch])
            yield Switch(link.switch, near=corner, action=action, name=name)
        elif link.plate:
            name = f"{link.name}-plate"
            spot = next(corners[link.plate])
            yield replace(remote, needs=(Held((name,)),))
            yield Zone(
                link.plate,
                rect(*spot, FIXTURE_SIZE, FIXTURE_SIZE),
                enter=Action("Door_Open", tag=link.name),
                leave=Action("Door_Close", tag=link.name),
                style=replace(self.style, floor_texture=PLATE_TEXTURE),
                name=name,
            )

    def _keys(self) -> Iterator[Key]:
        """One key for every color, in an order that works from the first room."""
        rooms: dict[str, list[str]] = {}
        for link in self.links:
            if link.lock:
                rooms.setdefault(link.lock, []).extend([link.key] if link.key else [])
        while rooms:
            reached = self._reach({*rooms})
            open_first = (
                lock for lock, keys in rooms.items() if not keys or reached & {*keys}
            )
            lock = next(open_first, next(iter(rooms)))
            yield Key(lock, tuple(dict.fromkeys(rooms.pop(lock))))

    def _reach(self, closed: set[str]) -> set[str]:
        """The rooms that are connected to the first one without some locks."""
        graph = nx.Graph()
        graph.add_nodes_from(self.rooms)
        graph.add_edges_from(
            (link.start, link.end) for link in self.links if link.lock not in closed
        )
        reached: set[str] = nx.node_connected_component(graph, self.rooms[0])
        return reached


def _place_once(graph: nx.Graph, rng: np.random.Generator) -> dict[str, Cell]:
    """Every room on the free cell that is closest to the rooms it is linked to."""
    cells: dict[str, Cell] = {}
    free: list[Cell] = [(0, 0)]
    for name in nx.dfs_preorder_nodes(graph):
        linked = [cells[other] for other in graph[name] if other in cells]
        costs = [sum(_steps(cell, other) for other in linked) for cell in free]
        closest = np.flatnonzero(np.array(costs) == min(costs))
        x, y = free.pop(int(rng.choice(closest)))
        cells[name] = x, y
        taken = {*cells.values(), *free}
        around = (x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)
        free += [cell for cell in around if cell not in taken]
    return cells


def _steps(first: Cell, second: Cell) -> int:
    return abs(first[0] - second[0]) + abs(first[1] - second[1])


def _length(link: Link, cells: dict[str, Cell]) -> int:
    return _steps(cells[link.start], cells[link.end])

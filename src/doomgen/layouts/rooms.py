"""Layouts of many rooms with passages between them."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import NamedTuple

import networkx as nx
import numpy as np
from shapely.geometry import Polygon

from doomgen.algorithms.mazes import RecursiveBacktracker, SpanningTree
from doomgen.algorithms.partitions import BSP, Partition
from doomgen.algorithms.randomness import stable_rng
from doomgen.construction.areas import NewName, Style
from doomgen.construction.site import Site
from doomgen.defaults import CEILING_HEIGHT, PASSAGE_WIDTH, STEP_DEPTH
from doomgen.engine.limits import (
    MAX_STEP_HEIGHT,
    PLAYER_HEIGHT,
    Height,
    Length,
    Number,
    Share,
)
from doomgen.engine.locks import Lock, use_name
from doomgen.layouts.heights import climb
from doomgen.parts.area import Area, AreaGroup
from doomgen.parts.base import Part
from doomgen.parts.corridors import AutoPassage
from doomgen.parts.doorways import Door, Doorway
from doomgen.parts.keys import Key
from doomgen.parts.passages import Opening
from doomgen.shapes import polygonal, polygons
from doomgen.storage import InvalidValue

Pair = tuple[str, str]


class RoomPlan(NamedTuple):
    """The outlines of rooms, and which of them could be and are joined."""

    outlines: dict[str, Polygon]
    neighbours: Collection[Pair]
    joined: Collection[Pair]
    """Those that are joined if there are no `links`."""


@dataclass(frozen=True)
class RoomLayout(Part, is_base=True):
    """Stands for areas called after its `name`, and for the passages between them.

    The name alone stands for all of them.
    """

    name: NewName = field(default="room", kw_only=True)
    gap: Number = field(default=0, kw_only=True)
    """Between neighbours; without one, the wall between joined rooms is missing."""
    width: Length = field(default=PASSAGE_WIDTH, kw_only=True)
    """Of doors and corridors."""
    links: SpanningTree | None = field(default=None, kw_only=True)
    """The maze algorithm that picks the neighbours to join."""
    loops: Share = field(default=0, kw_only=True)
    """Share of the other neighbours that are joined as well."""
    doors: Share = field(default=0, kw_only=True)
    """Share of the passages that get a door."""
    frames: Share = field(default=0, kw_only=True)
    """Share of the open passages without a gap that keep a wall with a frame."""
    locks: tuple[str, ...] = field(default=(), kw_only=True)
    """Locks such as `RED`. Each gets a key and a door that is the only way in."""
    floors: tuple[Height, ...] = field(default=(0,), kw_only=True)
    """Each room gets one of these, or only the first room with a `climb`."""
    climb: Number = field(default=0, kw_only=True)
    """How much higher or lower a room can be than the one before it."""
    drops: Share = field(default=0, kw_only=True)
    """Share of the other neighbours without a gap where players can jump down."""
    height: Length = field(default=CEILING_HEIGHT, kw_only=True)
    """From the floor of a room to its ceiling."""
    style: Style = field(default=Style(), kw_only=True)

    def __post_init__(self) -> None:
        object.__setattr__(self, "locks", tuple(use_name(x) for x in self.locks))
        super().__post_init__()
        if not self.floors:
            raise InvalidValue(("floors", "needs at least one height"))
        for lock in self.locks:
            if lock not in Lock.__members__ or not Lock[lock].keys:
                raise InvalidValue(("locks", f"{lock!r} is not a lock with a key"))

    @abstractmethod
    def plan(self, rng: np.random.Generator) -> RoomPlan:
        """Decide where the rooms are."""

    def expand(self, seed: int) -> Sequence[Part]:
        rng = stable_rng(seed, type(self).__name__, self.name)
        outlines, neighbours, joined = self.plan(rng)
        if not outlines:
            return (self,)
        if self.links:
            joined = _pick_links(self.links, outlines, neighbours, rng)
        extra = [
            pair
            for pair in neighbours
            if pair not in joined and rng.random() < self.loops
        ]
        distances = {
            pair: round(outlines[pair[0]].distance(outlines[pair[1]]), 3)
            for pair in (*joined, *extra)
        }
        floors = self._pick_floors(outlines, joined, rng)
        for pair in extra:
            if distances[pair] and not _has_room_for_steps(pair, floors, self.gap):
                del distances[pair]
        # Longer corridors can go around shorter ones, but not the other way.
        pairs = sorted(distances, key=distances.__getitem__)
        rooms = [
            Area(name, outline, floors[name], floors[name] + self.height, self.style)
            for name, outline in outlines.items()
        ]
        level = {pair for pair in pairs if _rise(pair, floors) <= MAX_STEP_HEIGHT}
        # A lift has no space for a door.
        possible = [pair for pair in pairs if pair in level or distances[pair]]
        with_door = {pair for pair in pairs if rng.random() < self.doors} & {*possible}
        apart = [pair for pair in neighbours if pair not in distances]
        drops = self._pick_drops(outlines, apart, floors, rng)
        locked = self._pick_locks([*pairs, *drops], possible, rng)
        framed = {
            pair
            for pair in pairs
            if self.frames and pair in level and not distances[pair]
            if rng.random() < self.frames
        }
        ways = [
            part
            for pair in pairs
            for part in self._connect(
                pair,
                is_apart=distances[pair] > 0,
                is_level=pair in level,
                has_frame=pair in framed,
                has_door=pair in with_door or pair in locked,
                lock=locked.get(pair),
            )
        ]
        ways += [Opening(*pair) for pair in drops]
        ways.sort(key=lambda part: isinstance(part, Door))
        group = AreaGroup(self.name, tuple(outlines))
        return [*rooms, *ways, *(Key(lock) for lock in locked.values()), group]

    def shape(self, site: Site) -> None:
        """Only a layout without rooms is still here."""
        hint = f"Every room has to be at least {self.width:g} wide."
        site.error(self, "found no space for a room", hint)

    def _connect(
        self,
        pair: Pair,
        *,
        is_apart: bool,
        is_level: bool,
        has_frame: bool,
        has_door: bool,
        lock: str | None,
    ) -> list[Part]:
        """The passage between two rooms, and the door in it or at one of its ends."""
        name = "-".join(pair)
        if has_door and not is_apart:
            return [Door(*pair, self.width, lock=lock, name=name)]
        if has_frame:
            return [Doorway(*pair, self.width, self.style, name=name)]
        passage = AutoPassage(*pair, self.width, self.style, name=name)
        if not has_door:
            return [passage]
        door = Door(*passage.door_ends(is_level), self.width, lock=lock)
        return [passage, door]

    def _pick_floors(
        self,
        outlines: Collection[str],
        pairs: Collection[Pair],
        rng: np.random.Generator,
    ) -> dict[str, int]:
        """Any of the floors for every room, or one close to that of the last room."""
        if self.climb:
            first = int(rng.choice(self.floors))
            return climb(outlines, pairs, self.climb, rng, first)
        return {name: int(rng.choice(self.floors)) for name in outlines}

    def _pick_drops(
        self,
        outlines: Mapping[str, Polygon],
        pairs: Collection[Pair],
        floors: Mapping[str, int],
        rng: np.random.Generator,
    ) -> list[Pair]:
        """Some of the neighbours that are not joined, the higher one first."""
        highest = self.height - PLAYER_HEIGHT
        return [
            pair if floors[pair[0]] > floors[pair[1]] else pair[::-1]
            for pair in pairs
            if self.drops and MAX_STEP_HEIGHT < _rise(pair, floors) <= highest
            if outlines[pair[0]].intersection(outlines[pair[1]]).length
            >= 2 * self.width
            if rng.random() < self.drops
        ]

    def _pick_locks(
        self, ways: Collection[Pair], possible: Sequence[Pair], rng: np.random.Generator
    ) -> dict[Pair, str]:
        """Passages that rooms cannot do without, each with its lock."""
        if not self.locks:
            return {}
        only_ways = {frozenset(pair) for pair in nx.bridges(nx.Graph(ways))}
        found = [pair for pair in possible if frozenset(pair) in only_ways]
        order = rng.permutation(len(found)).tolist()
        return {
            found[index]: lock for index, lock in zip(order, self.locks, strict=False)
        }


def _has_room_for_steps(pair: Pair, floors: Mapping[str, int], gap: int) -> bool:
    return _rise(pair, floors) / MAX_STEP_HEIGHT * STEP_DEPTH <= gap


def _rise(pair: Pair, floors: Mapping[str, int]) -> int:
    return abs(floors[pair[0]] - floors[pair[1]])


@dataclass(frozen=True)
class Rooms(RoomLayout):
    """Rooms that divide a space, from `room 0` on.

    Any algorithm for the rooms works with any algorithm for the links. Pieces that
    are too small for a passage are left out.
    """

    outline: Polygon
    partition: Partition = BSP()
    """The algorithm that finds the rooms."""
    links: SpanningTree | None = field(default=RecursiveBacktracker(), kw_only=True)
    """The maze algorithm that picks the neighbours to join, or none to join all."""

    def plan(self, rng: np.random.Generator) -> RoomPlan:
        half = self.gap / 2
        space = polygonal(self.outline.buffer(half, join_style="mitre"))
        found = self.partition.split(space, self.gap, rng)
        narrowest = (self.gap + self.width) / 2
        pieces = [one for one in found if not one.buffer(-narrowest).is_empty]
        graph = nx.Graph()
        graph.add_nodes_from(range(len(pieces)))
        graph.add_edges_from(self.partition.neighbours(pieces, self.width + self.gap))
        groups = nx.connected_components(graph)
        kept = sorted(max(groups, key=len, default=()))
        names = {piece: f"{self.name} {n}" for n, piece in enumerate(kept)}
        outlines = {
            name: max(
                polygons(pieces[piece].buffer(-half, join_style="mitre")),
                key=lambda room: room.area,
            )
            for piece, name in names.items()
        }
        neighbours = [
            (names[one], names[other]) for one, other in graph.edges if one in names
        ]
        return RoomPlan(outlines, neighbours, neighbours)


def _pick_links(
    links: SpanningTree,
    outlines: dict[str, Polygon],
    neighbours: Collection[Pair],
    rng: np.random.Generator,
) -> list[Pair]:
    """The neighbours that a maze algorithm joins, in their order."""
    names = [*outlines]
    numbers = {name: number for number, name in enumerate(names)}
    graph = nx.Graph()
    for name, number in numbers.items():
        graph.add_node(number, at=outlines[name].centroid.coords[0])
    graph.add_edges_from((numbers[start], numbers[end]) for start, end in neighbours)
    joined = {frozenset((names[a], names[b])) for a, b in links.join(graph, rng)}
    return [pair for pair in neighbours if frozenset(pair) in joined]

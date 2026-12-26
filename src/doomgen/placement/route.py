"""In which order players see the rooms of a map."""

from __future__ import annotations

import math
from collections.abc import Mapping

import networkx as nx

from doomgen.construction.movement import Movement
from doomgen.construction.state import SiteState
from doomgen.placement.walks import Place, Walks, find_walks


class Route:
    """The `rooms` that players reach, from the first one on.

    Rooms behind a locked door come after those where its key can be. The others are
    in the order of their distance.
    """

    def __init__(self, site: SiteState, movement: Movement, goal: Place | None = None):
        """The goal is the exit by default, or else the room that is farthest away.

        Raises `UnknownName`. There has to be a player start.
        """
        steps: dict[str, int] = {}
        for step, findings in enumerate(movement.rounds()):
            for area in findings.areas:
                steps.setdefault(area, step)
        walks = find_walks(site, movement)
        walked = {
            area.name: walks.distance(movement.starts[0], area.name)
            for area in site.areas
            if area.name in steps
        }
        self.rooms = sorted(walked, key=lambda room: (steps[room], walked[room]))
        self._ways = _find_ways(site, movement, walks, steps)
        exits = (one.area for one in movement.starters if one.action.ends_map)
        goal = goal or next(exits, None) or max(walked, key=walked.__getitem__)
        self._progress = {
            room: _share(distance, walks.distance(room, goal))
            for room, distance in walked.items()
        }

    def before(self, room: str) -> str:
        """The room that players pass last on the way to this one.

        For the room where they start, it is the room itself.
        """
        *passed, _ = self._ways.get(room, [room])
        return next((area for area in reversed(passed) if area in self.rooms), room)

    def progress(self, room: str) -> float:
        """How far a room is on the way to the goal, from 0 to 1."""
        return self._progress.get(room, 0)


def _find_ways(
    site: SiteState, movement: Movement, walks: Walks, steps: Mapping[str, int]
) -> dict[str, list[str]]:
    """A short way from a player start to every area, as a list of areas.

    It only goes through doors that players can open by the time they get there.
    """
    ways = [(way.start, way.end) for way in site.ways if way.ignores_height]
    exits = [(area, other) for area in steps for other in movement.exits(area)]
    edges = [
        (start, end, math.dist(walks.center(start), walks.center(end)))
        for start, end in sorted({*ways, *exits})
        if {start, end} <= steps.keys()
    ]
    found: dict[str, list[str]] = {}
    for step in sorted({*steps.values()}):
        graph = nx.DiGraph()
        graph.add_nodes_from(movement.starts)
        graph.add_weighted_edges_from(edge for edge in edges if steps[edge[1]] <= step)
        found = {**nx.multi_source_dijkstra_path(graph, movement.starts), **found}
    return found


def _share(walked: float, left: float) -> float:
    if math.inf in (walked, left):
        return 0
    return walked / (walked + left) if walked else 0

"""Geometry engine that takes away some space of areas, such as the rock in caves."""

from __future__ import annotations

from collections.abc import Callable, Sequence

import networkx as nx
import numpy as np
import shapely
from networkx.algorithms.approximation import steiner_tree
from shapely.geometry import Polygon
from shapely.ops import unary_union

from doomgen.algorithms.randomness import stable_rng
from doomgen.defaults import CARVED_WIDTH
from doomgen.engine.limits import PLAYER_RADIUS
from doomgen.geometry.free_space import free_space, swept
from doomgen.geometry.polygon import PolygonGeometry
from doomgen.shapes import Bounds, Region, as_polygon, polygonal, polygons

CLEARANCE = PLAYER_RADIUS + 1
"""Space around the middle of players, also after corners move to whole units."""

DOORSTEP = 2
"""How far caves reach into a passage, so that a single straight line is in between.

Without it, moving corners to whole units would leave thin strips along the outline.
"""

Carve = Callable[[Region, np.random.Generator], Region]
"""The space that is left of an outline."""


class CarvedGeometry(PolygonGeometry):
    """Areas are open where an algorithm says so and where they meet others.

    Everything in them is connected, and players fit through all of it.
    """

    def __init__(self, bounds: Bounds | None, carve: Carve, seed: int):
        super().__init__(bounds)
        self._carve = carve
        self._seed = seed

    def fit(
        self,
        outline: Region,
        fixed: Sequence[Region] = (),
        others: Sequence[Region] = (),
    ) -> Region:
        place = [round(end) for end in outline.bounds]
        carved = self._carve(outline, stable_rng(self._seed, "carve", *place))
        kept = _open_to_others(outline, others)
        region = polygonal(unary_union([carved, kept]).intersection(outline))
        return as_polygon(_make_walkable(region, outline))

    def open_towards(self, region: Region, whole: Region, passage: Region) -> Region:
        """The space of an area once a passage starts at the edge of its `whole` space."""
        mouth = passage.buffer(CARVED_WIDTH, join_style="mitre").intersection(whole)
        opened = _make_walkable(polygonal(unary_union([region, mouth])), whole)
        step = passage.intersection(whole.buffer(DOORSTEP, join_style="mitre"))
        return as_polygon(polygonal(unary_union([opened, step])))


def _open_to_others(outline: Region, others: Sequence[Region]) -> Region:
    """Space along the borders with other areas, and around those inside."""
    near = [other for other in others if not other.equals(outline)]
    near = [other for other in near if other.distance(outline) < 1e-6]
    inside = [other for other in near if outline.contains(other)]
    borders = [
        border
        for other in near
        if (border := other.intersection(outline)).length and not border.area
    ]
    return polygonal(
        unary_union([*inside, *borders]).buffer(CARVED_WIDTH, join_style="mitre")
    )


def _make_walkable(region: Region, whole: Region) -> Region:
    """The space without places too narrow for players, and with ways between pieces.

    If nothing is left of it, the area gets all of its space.
    """
    walkable = free_space(region, CLEARANCE)
    if walkable.is_empty:
        return whole
    if len(polygons(walkable)) > 1:
        walkable = _join_pieces(walkable, free_space(whole, CLEARANCE))
    return polygonal(_fill_specks(swept(walkable, CLEARANCE)).intersection(whole))


def _fill_specks(region: Region) -> Region:
    """The space without rock that is smaller than a player."""
    smallest = (2 * PLAYER_RADIUS) ** 2
    return polygonal(
        unary_union(
            [
                Polygon(
                    part.exterior,
                    [ring for ring in part.interiors if Polygon(ring).area >= smallest],
                )
                for part in polygons(region)
            ]
        )
    )


def _join_pieces(space: Region, whole: Region) -> Region:
    """A space with short ways between its pieces, which also stay in the whole."""
    pieces = polygons(space)
    corners = shapely.points(shapely.get_coordinates(whole))
    places = np.array([*pieces, *corners], dtype=object)
    inner = whole.buffer(1e-6)
    graph = nx.Graph()
    for number in range(len(places)):
        lines = shapely.shortest_line(places[number], places[:number])
        for other in np.flatnonzero(shapely.covers(inner, lines)).tolist():
            graph.add_edge(number, other, weight=lines[other].length)
    ways = [
        shapely.shortest_line(places[start], places[end])
        for nodes in nx.connected_components(graph)
        if len(ends := [node for node in nodes if node < len(pieces)]) > 1
        for start, end in steiner_tree(graph.subgraph(nodes), sorted(ends)).edges
    ]
    width = CARVED_WIDTH / 2 - CLEARANCE
    return polygonal(unary_union([space, *(swept(way, width) for way in ways)]))

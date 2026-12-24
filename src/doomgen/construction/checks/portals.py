"""Checks on the portals between storeys."""

from __future__ import annotations

import networkx as nx

from doomgen.construction.checks.base import Check
from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import Movement
from doomgen.shapes import XY


class StoreyCheck(Check):
    """Reports portals that disagree about where one storey is above another."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        if not site.portals:
            return
        storeys = _find_storeys(site)
        places = _find_places(site, storeys)
        for portal in site.portals:
            lower, upper = storeys[portal.lower], storeys[portal.upper]
            if lower == upper:
                message = "both ends are in the same storey"
                hint = "Do not join the areas in another way than by shafts."
                site.error(portal.owner, message, hint)
            elif _add(places[lower], portal.shift) != places[upper]:
                x, y = _add(places[upper], places[lower], -1)
                message = "does not go straight up, compared to other shafts"
                hint = f"From its lower end to its upper one, go ({x:g}, {y:g})."
                site.error(portal.owner, message, hint)


def _find_storeys(site: FinishedSite) -> dict[str, int]:
    """A number for every area, the same for those that are joined on the plan."""
    touching = set(map(frozenset, site.plan.layout.touching_pairs()))
    graph = nx.Graph(map(tuple, touching & site.plan.connections.keys()))
    graph.add_nodes_from(site.plan.areas)
    return {
        area: number
        for number, areas in enumerate(nx.connected_components(graph))
        for area in areas
    }


def _find_places(site: FinishedSite, storeys: dict[str, int]) -> dict[int, XY]:
    """Where on the plan the same spot is in every storey, by the first portals."""
    graph = nx.DiGraph()
    for portal in site.portals:
        x, y = portal.shift
        lower, upper = storeys[portal.lower], storeys[portal.upper]
        if not graph.has_edge(lower, upper):
            graph.add_edge(lower, upper, shift=(x, y))
            graph.add_edge(upper, lower, shift=(-x, -y))
    places: dict[int, XY] = {}
    for first in graph:
        if first not in places:
            places[first] = 0, 0
            for start, end in nx.bfs_edges(graph, first):
                places[end] = _add(places[start], graph.edges[start, end]["shift"])
    return places


def _add(place: XY, shift: XY, times: int = 1) -> XY:
    return place[0] + times * shift[0], place[1] + times * shift[1]

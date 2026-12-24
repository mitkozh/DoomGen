"""A graph of spots between which players walk straight ahead."""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from typing import Any

import networkx as nx
import numpy as np
import shapely
from numpy.typing import NDArray
from scipy.spatial import Delaunay, QhullError

from doomgen.shapes import XY, Region


def build_nav_graph(floor: Region, places: Sequence[tuple[XY, str]]) -> nx.Graph:
    """Join neighbouring spots if there is floor all the way between them.

    The `places` are spots with the name of their area. Nodes have a `position` and an
    `area`, edges their length as `weight`.
    """
    graph = nx.Graph()
    for number, (spot, area) in enumerate(places):
        graph.add_node(number, position=spot, area=area)
    points = np.array([spot for spot, _ in places]).reshape(-1, 2)
    pairs = _neighbours(points)
    lines = shapely.linestrings(points[pairs])
    walkable = shapely.covers(floor, lines)
    lengths = shapely.length(lines)
    for (start, end), length in zip(
        pairs[walkable].tolist(), lengths[walkable].tolist(), strict=True
    ):
        graph.add_edge(start, end, weight=length)
    return graph


def _neighbours(points: NDArray[Any]) -> NDArray[Any]:
    """Pairs of points that are next to each other, each pair once."""
    try:
        corners = Delaunay(points).simplices
        pairs = np.vstack([corners[:, [0, 1]], corners[:, [1, 2]], corners[:, [0, 2]]])
    except (QhullError, ValueError):
        # Too few points, or all on one line.
        order = np.lexsort(points.T)
        pairs = np.array([*itertools.pairwise(order)], dtype=int).reshape(-1, 2)
    found: NDArray[Any] = np.unique(np.sort(pairs, axis=1), axis=0)
    return found

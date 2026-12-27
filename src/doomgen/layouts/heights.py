"""Rooms at different heights."""

from __future__ import annotations

from collections.abc import Collection

import networkx as nx
import numpy as np


def climb(
    rooms: Collection[str],
    ways: Collection[tuple[str, str]],
    change: int,
    rng: np.random.Generator,
    first_floor: int = 0,
) -> dict[str, int]:
    """Floors that go up or down by `change`, or stay, from each room to the next."""
    if not change:
        return dict.fromkeys(rooms, first_floor)
    graph = nx.Graph(ways)
    graph.add_nodes_from(rooms)
    floors: dict[str, int] = {}
    for first in rooms:
        if first in floors:
            continue
        floors[first] = first_floor
        for before, name in nx.bfs_edges(graph, first):
            floors[name] = floors[before] + int(rng.integers(-1, 2)) * change
    return floors

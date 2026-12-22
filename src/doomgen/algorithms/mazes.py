"""Algorithms that join neighbours so that one way leads from any of them to any other."""

from __future__ import annotations

import math
from abc import abstractmethod
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass
from typing import Annotated, TypeAlias

import networkx as nx
import numpy as np
from networkx.utils import UnionFind

from doomgen.algorithms.randomness import pick
from doomgen.storage import Between, Storable

Edge: TypeAlias = tuple[int, int]


@dataclass(frozen=True)
class SpanningTree(Storable, is_base=True):
    """Picks the passages of a maze."""

    def join(self, graph: nx.Graph, rng: np.random.Generator) -> list[Edge]:
        """The edges that join each connected piece of a graph without loops.

        Its nodes are numbers, with their place as `at`.
        """
        pieces = [sorted(piece) for piece in nx.connected_components(graph)]
        return [
            edge
            for piece in pieces
            if len(piece) > 1
            for edge in self.span(graph.subgraph(piece), rng)
        ]

    @abstractmethod
    def span(self, graph: nx.Graph, rng: np.random.Generator) -> Iterable[Edge]:
        """The edges for a graph in one piece."""


@dataclass(frozen=True)
class GrowingTree(SpanningTree):
    """Goes on from the newest room or from a random one.

    The more often it is the newest, the longer the ways get.
    """

    newest: Annotated[float, Between(0, 1)] = 0.5
    """How often it is the newest."""

    def span(self, graph: nx.Graph, rng: np.random.Generator) -> Iterator[Edge]:
        active = [_any_node(graph, rng)]
        seen = set(active)
        while active:
            is_newest = self.newest == 1 or rng.random() < self.newest
            index = -1 if is_newest else int(rng.integers(len(active)))
            node = active[index]
            around = _unseen(graph, node, seen)
            if not around:
                active.pop(index)
                continue
            following = pick(around, rng)
            seen.add(following)
            active.append(following)
            yield node, following


@dataclass(frozen=True)
class RecursiveBacktracker(SpanningTree):
    """Long winding ways with few dead ends, from a randomized depth-first search."""

    def span(self, graph: nx.Graph, rng: np.random.Generator) -> Iterable[Edge]:
        return GrowingTree(1).span(graph, rng)


@dataclass(frozen=True)
class HuntAndKill(SpanningTree):
    """Long winding ways, from walks that start beside the ones before."""

    def span(self, graph: nx.Graph, rng: np.random.Generator) -> Iterator[Edge]:
        node = _any_node(graph, rng)
        seen = {node}
        while True:
            while around := _unseen(graph, node, seen):
                following = pick(around, rng)
                seen.add(following)
                yield node, following
                node = following
            beside = (n for n in graph if n not in seen and seen & {*graph[n]})
            found = next(beside, None)
            if found is None:
                return
            yield pick([n for n in graph[found] if n in seen], rng), found
            seen.add(found)
            node = found


@dataclass(frozen=True)
class Prim(SpanningTree):
    """Many short dead ends that spread from one room, from randomized Prim's."""

    def span(self, graph: nx.Graph, rng: np.random.Generator) -> Iterator[Edge]:
        first = _any_node(graph, rng)
        seen = {first}
        walls = [(first, other) for other in graph[first]]
        while walls:
            index = int(rng.integers(len(walls)))
            walls[index], walls[-1] = walls[-1], walls[index]
            start, end = walls.pop()
            if end in seen:
                continue
            seen.add(end)
            walls += [(end, other) for other in graph[end] if other not in seen]
            yield start, end


@dataclass(frozen=True)
class Kruskal(SpanningTree):
    """Many short dead ends all over the maze, from randomized Kruskal's."""

    def span(self, graph: nx.Graph, rng: np.random.Generator) -> Iterator[Edge]:
        edges = [*graph.edges]
        yield from _join_sets((edges[i] for i in rng.permutation(len(edges))), ())


@dataclass(frozen=True)
class Wilson(SpanningTree):
    """Any possible maze with the same chance, from random walks without their loops."""

    def span(self, graph: nx.Graph, rng: np.random.Generator) -> Iterator[Edge]:
        nodes = [*graph]
        seen = {_any_node(graph, rng)}
        for start in nodes:
            # Each node only keeps where the walk left it last, which erases loops.
            following: dict[int, int] = {}
            node = start
            while node not in seen:
                following[node] = pick([*graph[node]], rng)
                node = following[node]
            node = start
            while node not in seen:
                seen.add(node)
                yield node, following[node]
                node = following[node]


@dataclass(frozen=True)
class AldousBroder(SpanningTree):
    """Any possible maze with the same chance, from one long random walk."""

    def span(self, graph: nx.Graph, rng: np.random.Generator) -> Iterator[Edge]:
        node = _any_node(graph, rng)
        seen = {node}
        while len(seen) < len(graph):
            following = pick([*graph[node]], rng)
            if following not in seen:
                seen.add(following)
                yield node, following
            node = following


@dataclass(frozen=True)
class RecursiveDivision(SpanningTree):
    """Long straight walls with one way through, which divide the space in two."""

    def span(self, graph: nx.Graph, rng: np.random.Generator) -> Iterator[Edge]:
        halves = self._divide(graph, rng)
        pieces = [
            piece
            for half in halves
            for piece in nx.connected_components(graph.subgraph(half))
        ]
        for piece in pieces:
            if len(piece) > 1:
                yield from self.span(graph.subgraph(sorted(piece)), rng)
        edges = [*graph.edges]
        yield from _join_sets((edges[i] for i in rng.permutation(len(edges))), pieces)

    def _divide(
        self, graph: nx.Graph, rng: np.random.Generator
    ) -> tuple[list[int], list[int]]:
        """Split the nodes with a wall across the longer side."""
        nodes = sorted(graph)
        places = np.round([graph.nodes[node]["at"] for node in nodes], 6)
        sides = np.round(np.ptp(places, axis=0), 6)
        axis = pick(np.flatnonzero(sides == sides.max()).tolist(), rng)
        steps = np.unique(places[:, axis])
        if len(steps) == 1:
            return nodes[:1], nodes[1:]
        wall = pick(steps.tolist()[1:], rng)
        first = [
            node for node, at in zip(nodes, places, strict=True) if at[axis] < wall
        ]
        return first, [node for node in nodes if node not in {*first}]


@dataclass(frozen=True)
class MinimumSpanningTree(SpanningTree):
    """The shortest passages that join all rooms."""

    def span(self, graph: nx.Graph, rng: np.random.Generator) -> Iterator[Edge]:
        places = graph.nodes(data="at")
        yield from _join_sets(
            sorted(graph.edges, key=lambda edge: math.dist(*(places[n] for n in edge))),
            (),
        )


def _any_node(graph: nx.Graph, rng: np.random.Generator) -> int:
    nodes: list[int] = sorted(graph)
    return pick(nodes, rng)


def _unseen(graph: nx.Graph, node: int, seen: Collection[int]) -> list[int]:
    return [other for other in graph[node] if other not in seen]


def _join_sets(edges: Iterable[Edge], joined: Iterable[set[int]]) -> Iterator[Edge]:
    """The edges, one after the other, that link two sets of nodes."""
    sets = UnionFind()
    for nodes in joined:
        sets.union(*nodes)
    for start, end in edges:
        if sets[start] != sets[end]:
            sets.union(start, end)
            yield start, end

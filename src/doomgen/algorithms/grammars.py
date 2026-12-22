"""Graph grammars, which replace pieces of a graph by larger ones."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import TypeVar

LabelT = TypeVar("LabelT")
LabelledEdge = tuple[str, str, LabelT]
"""Start, end and what kind of edge it is."""


def find_matches(
    pattern: Sequence[LabelledEdge[LabelT]], graph: Sequence[LabelledEdge[LabelT]]
) -> Iterator[tuple[dict[str, str], tuple[int, ...]]]:
    """Where a pattern is in a graph: the nodes for its names, and the edges.

    Different names always stand for different nodes.
    """
    yield from _match(pattern, graph, {}, ())


def _match(
    pattern: Sequence[LabelledEdge[LabelT]],
    graph: Sequence[LabelledEdge[LabelT]],
    names: Mapping[str, str],
    used: tuple[int, ...],
) -> Iterator[tuple[dict[str, str], tuple[int, ...]]]:
    if not pattern:
        yield dict(names), used
        return
    (start, end, label), *rest = pattern
    for number, (first, second, other) in enumerate(graph):
        if number in used or label != other:
            continue
        found = _bind(_bind(names, start, first), end, second)
        if found is not None:
            yield from _match(rest, graph, found, (*used, number))


def _bind(
    names: Mapping[str, str] | None, name: str, node: str
) -> dict[str, str] | None:
    """The names with one more, or None if it stands for another node already."""
    if names is None or names.get(name, node) != node:
        return None
    if name not in names and node in names.values():
        return None
    return {**names, name: node}

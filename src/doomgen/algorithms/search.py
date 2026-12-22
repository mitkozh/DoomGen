"""Search-based generation, which improves candidates step by step."""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Generic, NamedTuple, TypeVar

import numpy as np

from doomgen.algorithms.randomness import pick

T = TypeVar("T")
Draw = Callable[[np.random.Generator], T]
Change = Callable[[T, np.random.Generator], T]


class Elite(NamedTuple, Generic[T]):
    """The best candidate of a niche."""

    candidate: T
    score: float


def map_elites(
    draw: Draw[T],
    mutate: Change[T],
    judge: Callable[[T], tuple[float, Hashable] | None],
    tries: int = 1000,
    first: int = 100,
    seed: int = 0,
) -> dict[Hashable, Elite[T]]:
    """The best candidate of every niche, found with MAP-Elites.

    The `first` candidates are drawn at random, and all later ones are changed copies
    of the best so far. `judge` gives the score and the niche of a candidate, such as
    its number of rooms, or None if it cannot be used.
    """
    rng = np.random.default_rng(seed)
    elites: dict[Hashable, Elite[T]] = {}
    for number in range(tries):
        if number < first or not elites:
            candidate = draw(rng)
        else:
            candidate = mutate(pick([*elites.values()], rng).candidate, rng)
        found = judge(candidate)
        if found is None:
            continue
        score, niche = found
        if niche not in elites or elites[niche].score < score:
            elites[niche] = Elite(candidate, score)
    return elites


def evolve(
    draw: Draw[T],
    mutate: Change[T],
    score: Callable[[T], float],
    cross: Callable[[T, T, np.random.Generator], T] | None = None,
    size: int = 20,
    generations: int = 20,
    seed: int = 0,
) -> T:
    """The best candidate after some generations of a genetic algorithm.

    Parents win a tournament of two. The best one always stays, so later generations
    are never worse. Without `cross`, every child has a single parent.
    """
    if size < 1:
        raise ValueError("size has to be at least 1")
    rng = np.random.default_rng(seed)

    def choose() -> T:
        one, other = (int(number) for number in rng.integers(size, size=2))
        return people[one] if scores[one] >= scores[other] else people[other]

    people = [draw(rng) for _ in range(size)]
    scores = [score(one) for one in people]
    for _ in range(generations):
        best = int(np.argmax(scores))
        children: list[T] = []
        while len(children) < size - 1:
            child = cross(choose(), choose(), rng) if cross else choose()
            children.append(mutate(child, rng))
        people = [people[best], *children]
        scores = [scores[best], *map(score, children)]
    return people[int(np.argmax(scores))]

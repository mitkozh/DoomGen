"""Finding a map that is good enough."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import TypeAlias

from doomgen.map.map import Map
from doomgen.map.plan import MapPlan

Rule: TypeAlias = Callable[[MapPlan], bool]
"""Tells whether a map is good enough, such as `lambda plan: len(plan.areas) > 9`."""


def is_valid(candidate: Map, rules: Iterable[Rule] = ()) -> bool:
    """Whether a map has no errors and follows all rules."""
    if any(problem.is_error for problem in candidate.problems()):
        return False
    return all(rule(candidate.plan()) for rule in rules)


def first_valid(
    make_map: Callable[[int], Map], seeds: Iterable[int], rules: Sequence[Rule] = ()
) -> Map:
    """The first map without errors that follows all rules.

    Raises `ValueError` if there is none.
    """
    candidates = map(make_map, seeds)
    found = next((one for one in candidates if is_valid(one, rules)), None)
    if found is None:
        raise ValueError("no seed gives a map without errors that follows all rules")
    return found

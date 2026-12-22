"""Sequences in which every step depends on the one before."""

from __future__ import annotations

import itertools
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Self

import numpy as np

from doomgen.storage import InvalidValue, Storable


@dataclass(frozen=True)
class MarkovChain(Storable):
    """Goes from state to state, each with a chance that depends on the last one."""

    chances: Mapping[str, Mapping[str, float]]
    """How likely each state follows another; only how they compare matters."""
    first: str
    """Where every sequence starts."""

    def __post_init__(self) -> None:
        super().__post_init__()
        for state, following in self.chances.items():
            if min(following.values(), default=0) < 0:
                raise InvalidValue(("chances", f"{state!r} has a negative one"))

    @classmethod
    def learn(cls, examples: Iterable[Sequence[str]]) -> Self:
        """The chain that follows the pairs in some sequences.

        All of them have to start with the same state.
        """
        examples = [*examples]
        starts = {example[0] for example in examples if example}
        if len(starts) != 1:
            raise ValueError("all examples need the same first state")
        counts: defaultdict[str, Counter[str]] = defaultdict(Counter)
        for example in examples:
            for state, following in itertools.pairwise(example):
                counts[state][following] += 1
        chances = {
            state: {name: float(count) for name, count in found.items()}
            for state, found in counts.items()
        }
        return cls(chances, starts.pop())

    def walk(self, count: int, rng: np.random.Generator) -> list[str]:
        """Up to `count` states; it stops at one that nothing follows."""
        found = [self.first]
        while len(found) < count:
            following = self.chances.get(found[-1], {})
            total = sum(following.values())
            if not total:
                break
            shares = [chance / total for chance in following.values()]
            found.append([*following][int(rng.choice(len(shares), p=shares))])
        return found

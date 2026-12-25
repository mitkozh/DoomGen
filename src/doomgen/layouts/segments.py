"""Levels that are made of pieces in a row."""

from __future__ import annotations

import itertools
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from doomgen.algorithms.randomness import stable_rng
from doomgen.algorithms.sequences import MarkovChain
from doomgen.construction.areas import NewName, Point
from doomgen.engine.limits import Count, Length
from doomgen.layouts.copies import Prefab
from doomgen.layouts.joining import join_pieces
from doomgen.parts.base import Part
from doomgen.storage import InvalidValue, Storable


@dataclass(frozen=True)
class Segment(Storable):
    """Parts around the point (0, 0) that others come before and after."""

    parts: tuple[Part, ...]
    length: Length = 512
    """From the left to the right end."""


@dataclass(frozen=True)
class SegmentChain(Part):
    """Puts segments next to each other, in an order that a Markov chain picks.

    The areas of the first one start with `segment 0`, and `segment` stands for all.
    Players get from one to the next where areas of both touch.
    """

    segments: Mapping[str, Segment]
    order: MarkovChain
    """Its states are the names of the segments."""
    count: Count = 10
    last: str | None = field(default=None, kw_only=True)
    """A segment that comes after all others, such as one with an exit."""
    at: Point = (0, 0)
    """The middle of the first segment."""
    name: NewName = field(default="segment", kw_only=True)

    def __post_init__(self) -> None:
        super().__post_init__()
        used = {self.order.first, *self.order.chances, self.last or self.order.first}
        used |= {name for chances in self.order.chances.values() for name in chances}
        if missing := used - {*self.segments}:
            raise InvalidValue(("segments", f"has no {', '.join(sorted(missing))}"))

    def expand(self, seed: int) -> Sequence[Part]:
        kinds = self.order.walk(self.count, stable_rng(seed, "segments", self.name))
        chosen = [self.segments[kind] for kind in kinds]
        if self.last is not None:
            chosen.append(self.segments[self.last])
        lengths = [segment.length for segment in chosen]
        ends = itertools.accumulate(lengths, initial=-lengths[0] / 2)
        placed = [
            Prefab(
                f"{self.name} {number}",
                segment.parts,
                (self.at[0] + end + segment.length / 2, self.at[1]),
            ).expand(seed)
            for number, (segment, end) in enumerate(zip(chosen, ends, strict=False))
        ]
        return join_pieces(self.name, placed, itertools.pairwise(placed))

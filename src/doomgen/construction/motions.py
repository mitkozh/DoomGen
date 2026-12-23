"""How floors and ceilings can move while the map is played."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, replace

from doomgen.engine.limits import (
    MAP_MAX_COORD,
    MAP_MIN_COORD,
    MAX_STEP_HEIGHT,
    PLAYER_HEIGHT,
)
from doomgen.storage import Storable


@dataclass(frozen=True)
class Heights(Storable):
    """Where a floor can be."""

    lowest: float
    highest: float


@dataclass(frozen=True)
class Level:
    """A floor to stand on, with the highest position of the ceiling above it."""

    floor: Heights
    ceiling: float


class Motion(ABC):
    """A way in which an area moves."""

    @abstractmethod
    def apply(self, level: Level, neighbours: Sequence[Level]) -> Level:
        """The heights that floor and ceiling get to while no neighbour moves."""


@dataclass(frozen=True)
class Moves(Motion):
    """The floor gets anywhere within the given heights."""

    floor: Heights

    def apply(self, level: Level, neighbours: Sequence[Level]) -> Level:
        lowest = min(level.floor.lowest, self.floor.lowest)
        highest = max(level.floor.highest, self.floor.highest)
        return replace(level, floor=Heights(lowest, highest))


@dataclass(frozen=True)
class MovesAnywhere(Motion):
    """Nothing is known about where floor and ceiling go."""

    def apply(self, level: Level, neighbours: Sequence[Level]) -> Level:
        return Level(Heights(MAP_MIN_COORD, MAP_MAX_COORD), MAP_MAX_COORD)


def rise(start: Level, end: Level) -> float:
    """How far players have to climb at least from one level to the other."""
    return end.floor.lowest - start.floor.highest


def headroom(start: Level, end: Level) -> float:
    """The most space that players get between both levels."""
    foot = max(start.floor.lowest, end.floor.lowest)
    return min(start.ceiling, end.ceiling) - foot


def can_step(start: Level, end: Level) -> bool:
    """Whether players get from one level to the other at some moment."""
    foot = max(start.floor.lowest, end.floor.lowest - MAX_STEP_HEIGHT)
    room = min(start.ceiling, end.ceiling) - max(foot, end.floor.lowest)
    return foot <= start.floor.highest and room >= PLAYER_HEIGHT

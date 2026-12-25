"""Copies of parts in other places."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from doomgen.construction.areas import Angle, NewName, Point
from doomgen.engine.things import ENGINE_THINGS, PLAYER_STARTS
from doomgen.geometry.transforms import Transform
from doomgen.parts.base import Part, expand_all
from doomgen.problems import UnknownName
from doomgen.storage import Role


@dataclass(frozen=True)
class Copy(ABC):
    """Works out the settings that a part has in a copy."""

    place: Transform
    shared: frozenset[str]
    """Names that the copy has in common with other parts."""

    def __call__(self, role: Role, value: Any) -> Any:
        if value is None:
            return value
        match role:
            case Role.OUTLINE:
                return self.place.region(value)
            case Role.POINT:
                return self.place.point(value)
            case Role.ANGLE:
                return self.place.direction(value)
            case Role.THING:
                return self.start(player) if (player := find_player(value)) else value
            case Role.NAME:
                return self._change_name(value)

    @abstractmethod
    def start(self, player: int) -> str:
        """The player start that the copy has instead of the one of this player."""

    @abstractmethod
    def rename(self, name: str) -> str:
        """The new name of an area or part; tags and ids are given as names, too."""

    def _change_name(self, name: int | str) -> int | str:
        if isinstance(name, int) or name in self.shared or not name:
            return name
        if not name.isdigit() and (player := find_player(name)):
            return self.start(player)
        return self.rename(name)


@dataclass(frozen=True)
class Prefab(Part):
    """Parts that were made around the point (0, 0), at another place.

    The area `hall` in the prefab `north` is called `north hall`, and scripts find
    its tag as `TAG_NORTH_HALL`. This way, the same parts can be used many times.
    """

    name: NewName
    parts: tuple[Part, ...]
    at: Point = (0, 0)
    angle: Angle = 0
    shared: tuple[str, ...] = ()
    """Areas, tags and ids from outside that its parts use."""

    def expand(self, seed: int) -> Sequence[Part]:
        place = Transform(self.angle, shift=self.at)
        copy = _Placed(place, frozenset(self.shared), self.name)
        return [part.changed(copy) for part in expand_all(self.parts, seed)]

    def __str__(self) -> str:
        return f"Prefab {self.name}"


@dataclass(frozen=True)
class _Placed(Copy):
    prefab: str

    def start(self, player: int) -> str:
        return start_of(player)

    def rename(self, name: str) -> str:
        return f"{self.prefab} {name}"


def find_player(kind: object) -> int | None:
    """Whose start this is, or None for something else."""
    try:
        number = ENGINE_THINGS.number(kind)  # type: ignore[arg-type]
    except (TypeError, UnknownName):
        return None
    return PLAYER_STARTS.index(number) + 1 if number in PLAYER_STARTS else None


def start_of(player: int) -> str:
    """The kind of thing at which a player starts."""
    return f"PLAYER{player}_START"

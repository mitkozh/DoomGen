"""The same parts for every team."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from doomgen.construction.areas import Point
from doomgen.engine.limits import Count
from doomgen.geometry.transforms import Transform
from doomgen.layouts.copies import Copy, find_player, start_of
from doomgen.parts.base import Part, expand_all
from doomgen.storage import InvalidValue


@dataclass(frozen=True)
class Symmetric(Part):
    """Repeats parts around a `center`, such as the base of each team.

    The first copy stays as it is. In the second one, the area `base` is called
    `base 2`, and the players come after those of the first. Whatever the seed
    places, such as `ScatteredThings`, is somewhere else in every copy. Corridors
    and stairs only look the same after turns of 90 degrees.
    """

    parts: tuple[Part, ...]
    copies: Count = 2
    mirror: bool = False
    """Whether the second copy is seen in a mirror instead of being turned."""
    center: Point = (0, 0)
    shared: tuple[str, ...] = ()
    """Areas, tags and ids that all copies use; those given as numbers always do."""

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.mirror and self.copies != 2:
            raise InvalidValue(("copies", "a mirror needs 2 copies"))

    def expand(self, seed: int) -> Sequence[Part]:
        parts = expand_all(self.parts, seed)
        players = {
            player
            for part in parts
            if (player := find_player(getattr(part, "kind", None)))
        }
        copies = [
            self._copy(number, max(players, default=0))
            for number in range(1, self.copies)
        ]
        return parts + [part.changed(copy) for copy in copies for part in parts]

    def _copy(self, number: int, players: int) -> Copy:
        angle = 0 if self.mirror else number * 360 / self.copies
        place = Transform(angle, self.mirror, self.center)
        return _Repeated(place, frozenset(self.shared), number, players)


@dataclass(frozen=True)
class _Repeated(Copy):
    number: int
    """How many copies there are before this one."""
    players: int
    """The number of players in every copy."""

    def start(self, player: int) -> str:
        return start_of(player + self.number * self.players)

    def rename(self, name: str) -> str:
        """Add the number of the copy; `stairs/1` belongs to `stairs`."""
        owner, slash, rest = name.partition("/")
        return f"{owner} {self.number + 1}{slash}{rest}"

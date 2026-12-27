"""The building block of every map."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field, replace
from enum import IntEnum

from doomgen.construction.areas import Name
from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import Movement
from doomgen.construction.site import Site
from doomgen.problems import Owner
from doomgen.storage import Storable


class Turn(IntEnum):
    """What a part waits for before it places things."""

    FIRST = 0
    AFTER_STARTS = 1
    AFTER_KEYS = 2


@dataclass(frozen=True)
class Part(Owner, Storable, is_base=True):
    """Something a map is made of.

    `place_all` runs its hooks in this order, each for all parts before the next one.
    """

    @property
    def is_decoration(self) -> bool:
        """Whether it only splits what all other parts leave of an area."""
        return False

    @property
    def turn(self) -> Turn:
        """When it populates the map."""
        return Turn.FIRST

    def alternatives(self) -> Sequence[Sequence[Part]]:
        """What can take its place if it does not work, the most similar first.

        An empty one means that the map can do without it.
        """
        return ()

    def expand(self, seed: int) -> Sequence[Part]:
        """The parts that it stands for, by default only itself."""
        return (self,)

    def shape(self, site: Site) -> None:
        """Reserve areas and place things."""

    def connect(self, site: Site) -> None:
        """Link areas, claiming the space in between."""

    def split(self, site: Site) -> None:
        """Take pieces out of areas, once all of them are linked."""

    def populate(self, site: Site) -> None:
        """Place things at spots that depend on the space that is left."""

    def check(self, site: FinishedSite, movement: Movement) -> None:
        """Report problems, once everything is in its place."""

    def __str__(self) -> str:
        return type(self).__name__


@dataclass(frozen=True)
class Named(Part, is_base=True):
    """A part that takes space under a name, by default one that describes it.

    Repeated default names get a number, such as `hall-exit 2`.
    """

    name: Name = field(default="", kw_only=True)

    @property
    def default_name(self) -> str:
        return type(self).__name__.lower()

    def __str__(self) -> str:
        return f"{type(self).__name__} {self.name or self.default_name}"


@dataclass(frozen=True)
class Group(Part):
    """Parts that belong together."""

    parts: tuple[Part, ...]

    def expand(self, seed: int) -> Sequence[Part]:
        return [found for part in self.parts for found in part.expand(seed)]


def place_all(parts: Sequence[Part], site: Site) -> None:
    """Give all parts their space and link them to their surroundings."""
    for part in parts:
        part.shape(site)
    site.fit_areas()
    for part in parts:
        part.connect(site)
    site.join_rest()
    for part in sorted(parts, key=lambda part: part.is_decoration):
        part.split(site)
    for part in sorted(parts, key=lambda part: part.turn):
        part.populate(site)


def expand_all(parts: Sequence[Part], seed: int) -> list[Part]:
    """All parts that `parts` stand for, each with a name if it can have one."""
    found = [single for part in parts for single in _expand(part, seed)]
    taken = {getattr(part, "name", "") for part in found}
    for index, part in enumerate(found):
        if isinstance(part, Named) and not part.name:
            name = _free_name(part.default_name, taken)
            taken.add(name)
            found[index] = replace(part, name=name)
    return found


def _expand(part: Part, seed: int) -> Iterator[Part]:
    for other in part.expand(seed):
        if other is part:
            yield part
        else:
            yield from _expand(other, seed)


def _free_name(name: str, taken: set[str]) -> str:
    number = 2
    choice = name
    while choice in taken:
        choice = f"{name} {number}"
        number += 1
    return choice

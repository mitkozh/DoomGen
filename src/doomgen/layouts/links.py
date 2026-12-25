"""Ways between rooms, and rules that turn a few of them into many."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Annotated

import numpy as np

from doomgen.algorithms.grammars import find_matches
from doomgen.algorithms.randomness import pick
from doomgen.construction.areas import Name
from doomgen.engine.limits import Count
from doomgen.engine.locks import Lock, use_name
from doomgen.storage import AtLeast, InvalidValue, Storable


@dataclass(frozen=True)
class Link(Storable):
    """A way between two rooms, which can have a door that somebody has to open."""

    start: Name
    end: Name
    lock: str | None = field(default=None, kw_only=True)
    """A `Lock` such as `RED`, for which there will be a key."""
    key: Name | None = field(default=None, kw_only=True)
    """The room with that key; the seed picks one that players reach without it."""
    switch: Name | None = field(default=None, kw_only=True)
    """The room with the switch that opens the door."""
    plate: Name | None = field(default=None, kw_only=True)
    """The room where a player has to stay so that another gets through the door."""

    def __post_init__(self) -> None:
        object.__setattr__(self, "lock", use_name(self.lock))
        super().__post_init__()
        if self.start == self.end:
            raise InvalidValue(("end", "a room cannot lead to itself"))
        if sum(way is not None for way in (self.lock, self.switch, self.plate)) > 1:
            raise InvalidValue(
                ("lock", "only one of lock, switch and plate can be set")
            )
        possible = [name for name, lock in Lock.__members__.items() if lock.keys]
        if self.lock is not None and self.lock not in possible:
            raise InvalidValue(("lock", f"has to be one of {', '.join(possible)}"))
        if self.key is not None and self.lock is None:
            raise InvalidValue(("key", "needs a lock"))

    @property
    def name(self) -> str:
        """That of the corridor, and the tag of its door."""
        return f"{self.start}-{self.end}"

    @property
    def rooms(self) -> tuple[str, ...]:
        """All rooms that it mentions."""
        names = self.start, self.end, self.key, self.switch, self.plate
        return tuple(name for name in names if name is not None)

    @property
    def lock_settings(self) -> tuple[str | None, ...]:
        """How it is closed, which has to be the same for a rule to replace it."""
        return self.lock, self.key, self.switch, self.plate

    def renamed(self, names: dict[str, str]) -> Link:
        """The same way between other rooms."""
        rooms = {
            part: names[name]
            for part in ("start", "end", "key", "switch", "plate")
            if (name := getattr(self, part)) is not None
        }
        return replace(self, **rooms)


@dataclass(frozen=True)
class RewriteRule(Storable):
    """Replaces some links by others, as in a graph grammar.

    Its names stand for any rooms. Those that are only in the new links stand for
    new rooms.
    """

    find: tuple[Link, ...]
    """Links to replace. Those of a map only fit if they are closed the same way."""
    into: tuple[Link, ...]
    weight: Annotated[float, AtLeast(0)] = field(default=1, kw_only=True)
    """How likely it is compared to other rules."""
    limit: Count | None = field(default=None, kw_only=True)
    """How often it can be used."""

    def __post_init__(self) -> None:
        super().__post_init__()
        if not self.find:
            raise InvalidValue(("find", "needs at least one link"))
        if any(link.key or link.switch or link.plate for link in self.find):
            raise InvalidValue(("find", "can only have links with a lock or without"))
        kept = {name for link in self.into for name in link.rooms}
        if lost := {name for link in self.find for name in link.rooms} - kept:
            raise InvalidValue(("into", f"leaves out {', '.join(sorted(lost))}"))


MISSION_RULES = (
    RewriteRule((Link("a", "b"),), (Link("a", "room"), Link("room", "b")), weight=2),
    RewriteRule((Link("a", "b"),), (Link("a", "b"), Link("a", "room"))),
    *(
        RewriteRule(
            (Link("a", "b"),),
            (Link("a", "b", lock=lock, key="vault"), Link("a", "vault")),
            limit=1,
        )
        for lock in ("RED", "BLUE", "YELLOW")
    ),
)
"""Longer ways, side rooms and locked doors with their keys in rooms nearby."""


def grow(
    links: Sequence[Link],
    rules: Sequence[RewriteRule],
    steps: int,
    rng: np.random.Generator,
) -> tuple[Link, ...]:
    """Use a random rule at a random place, again and again."""
    grown = [*links]
    used: Counter[int] = Counter()
    for _ in range(steps):
        found = _find_places(grown, rules, used)
        if not found:
            break
        weights = np.array([rules[number].weight for number in found])
        number = int(rng.choice([*found], p=weights / weights.sum()))
        names, places = pick(found[number], rng)
        used[number] += 1
        names = _name_new_rooms(rules[number], names, grown)
        new = [link.renamed(names) for link in rules[number].into]
        rest = [link for index, link in enumerate(grown) if index not in places]
        first = min(places)
        grown = [*rest[:first], *new, *rest[first:]]
    return tuple(grown)


def _find_places(
    links: Sequence[Link], rules: Sequence[RewriteRule], used: Counter[int]
) -> dict[int, list[tuple[dict[str, str], tuple[int, ...]]]]:
    """Where each of the rules fits, without those that fit nowhere."""
    graph = [(link.start, link.end, link.lock_settings) for link in links]
    found = {
        number: [
            *find_matches(
                [(link.start, link.end, link.lock_settings) for link in rule.find],
                graph,
            )
        ]
        for number, rule in enumerate(rules)
        if rule.weight and (rule.limit is None or used[number] < rule.limit)
    }
    return {number: places for number, places in found.items() if places}


def _name_new_rooms(
    rule: RewriteRule, names: dict[str, str], links: Sequence[Link]
) -> dict[str, str]:
    """The names with those of new rooms, which get a number if there are more."""
    taken = {name for link in links for name in link.rooms}
    for name in dict.fromkeys(name for link in rule.into for name in link.rooms):
        if name in names:
            continue
        choice, number = name, 2
        while choice in taken:
            choice, number = f"{name} {number}", number + 1
        names = {**names, name: choice}
        taken.add(choice)
    return names

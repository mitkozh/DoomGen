"""What has to happen before players can pass."""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import NamedTuple

import networkx as nx

from doomgen.construction.areas import Name, Tag
from doomgen.engine import LOCKS, THINGS
from doomgen.engine.actions import Action
from doomgen.engine.locks import lock_name, opens
from doomgen.engine.things import ThingType
from doomgen.storage import Storable


class Place(NamedTuple):
    """A piece of an area whose floor is connected."""

    area: str
    piece: int = 0


@dataclass(frozen=True)
class Exploration:
    """The names of the areas that a player gets to, and of the keys found there."""

    areas: frozenset[str] = frozenset()
    keys: frozenset[str] = frozenset()
    places: frozenset[Place] = frozenset()


@dataclass(frozen=True)
class Findings:
    """What all players find; everybody profits from actions that started."""

    players: tuple[Exploration, ...]
    started: frozenset[Action] = frozenset()
    scripted: frozenset[Tag] = frozenset()
    """The tags for which scripts can start an action at any moment."""

    @property
    def areas(self) -> frozenset[str]:
        """The areas that at least one player gets to."""
        return frozenset().union(*(player.areas for player in self.players))

    @property
    def keys(self) -> frozenset[str]:
        """The keys that at least one player finds."""
        return frozenset().union(*(player.keys for player in self.players))


@dataclass(frozen=True)
class Explanation:
    """Why a condition does not hold."""

    message: str
    hint: str


@dataclass(frozen=True)
class Condition(Storable, is_base=True):
    """Something that has to be true before a player can pass."""

    @abstractmethod
    def holds(self, player: Exploration, findings: Findings) -> bool:
        """Whether it is true for one of the players in `findings`."""

    @abstractmethod
    def explain(self, findings: Findings) -> Explanation:
        """Why it is not true for any player."""

    def __str__(self) -> str:
        """What has to happen, for summaries of a map."""
        return type(self).__name__

    def tags(self) -> Collection[Tag]:
        """Tags whose action has to start."""
        return ()

    def zones(self) -> Collection[str]:
        """Areas in which players have to stand."""
        return ()


@dataclass(frozen=True)
class HasKey(Condition):
    """The player has the keys for a lock, given as its number."""

    lock: int

    def holds(self, player: Exploration, findings: Findings) -> bool:
        return opens(player.keys, self.lock)

    def explain(self, findings: Findings) -> Explanation:
        found = set().union(*(player.keys for player in findings.players))
        wanted = " and ".join(
            " or ".join(ThingType(THINGS[key]).name for key in group)
            for group in LOCKS[self.lock]
            if not found.intersection(group)
        )
        hint = f"Players need {wanted or 'all of its keys'} before they get here."
        return Explanation("the key cannot be reached", hint)

    def __str__(self) -> str:
        return f"the key for {lock_name(self.lock)}"


@dataclass(frozen=True)
class Started(Condition):
    """An action for a tag has started, by a switch or a script."""

    tag: Tag
    action: Action | None = None
    """Only this one; any by default."""

    def holds(self, player: Exploration, findings: Findings) -> bool:
        if self.action:
            return self.action in findings.started
        started = {action.tag for action in findings.started}
        return self.tag in findings.scripted | started

    def explain(self, findings: Findings) -> Explanation:
        hint = "Players have to get there before it moves."
        return Explanation("what moves it cannot be reached", hint)

    def __str__(self) -> str:
        return f"an action for {self.tag}"

    def tags(self) -> Collection[Tag]:
        return (self.tag,)


@dataclass(frozen=True)
class Held(Condition):
    """While a player passes, another one stands in every area.

    An area that needs two players is listed twice.
    """

    areas: tuple[Name, ...]

    def holds(self, player: Exploration, findings: Findings) -> bool:
        others = [other for other in findings.players if other is not player]
        return _can_share(self.areas, others)

    def explain(self, findings: Findings) -> Explanation:
        return _explain_missing_players(self.areas)

    def __str__(self) -> str:
        return f"players in {', '.join(self.areas)}"

    def zones(self) -> Collection[str]:
        return self.areas


@dataclass(frozen=True)
class Pressed(Condition):
    """At some moment, a different player stands in every area.

    An area that needs two players is listed twice.
    """

    areas: tuple[Name, ...]

    def holds(self, player: Exploration, findings: Findings) -> bool:
        return _can_share(self.areas, findings.players)

    def explain(self, findings: Findings) -> Explanation:
        return _explain_missing_players(self.areas)

    def __str__(self) -> str:
        return f"players in {', '.join(self.areas)}"

    def zones(self) -> Collection[str]:
        return self.areas


def _explain_missing_players(areas: Sequence[str]) -> Explanation:
    return Explanation(
        f"not enough players can get to {' and '.join(areas)}",
        "Each of them needs a different player.",
    )


def _can_share(areas: Sequence[str], players: Sequence[Exploration]) -> bool:
    """Whether every area can get a player of its own."""
    graph = nx.Graph()
    places = [("area", number) for number in range(len(areas))]
    graph.add_nodes_from(places)
    graph.add_edges_from(
        (place, ("player", number))
        for place, area in zip(places, areas, strict=True)
        for number, player in enumerate(players)
        if area in player.areas
    )
    matching = nx.bipartite.maximum_matching(graph, top_nodes=places)
    return all(place in matching for place in places)

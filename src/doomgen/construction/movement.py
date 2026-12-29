"""Where players can go on a site."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from functools import cached_property
from typing import NamedTuple

import networkx as nx
from shapely.geometry import Point

from doomgen.construction.areas import Tag
from doomgen.construction.conditions import (
    Condition,
    Exploration,
    Findings,
    Place,
    Started,
)
from doomgen.construction.footing import Footing
from doomgen.construction.motions import Level, MovesAnywhere, can_step
from doomgen.construction.movers import find_motion
from doomgen.construction.numbering import Numbering
from doomgen.construction.starters import Starter, find_starters
from doomgen.construction.state import SiteState
from doomgen.construction.statements import AreaMotion, PlacedThing, Walk, Way
from doomgen.engine.actions import Action, IdKind
from doomgen.engine.things import PLAYER_STARTS, ThingFlags, ThingType, appears
from doomgen.problems import Owner
from doomgen.shapes import XY, Region

Holds = Callable[[Condition], bool]
Keys = frozenset[tuple[str, Place]]
SKILLS = (ThingFlags.EASY, ThingFlags.MEDIUM, ThingFlags.HARD)


class Floor(NamedTuple):
    """One of the floors in an area, counted from the lowest."""

    area: str
    level: int = 0


class Spot(NamedTuple):
    """A piece of a floor on which players walk around freely."""

    place: Place
    level: int = 0


class Movement:
    """Works out where players can go, once all areas have their final shape.

    Time is ignored: doors that close again and actions that end count as if
    players always came at the right moment. Scripts are trusted: they may move the
    areas whose tag they use to any height.
    """

    def __init__(self, site: SiteState):
        self._site = site
        self._numbers = Numbering(site)
        touching = {frozenset(pair) for pair in site.plan.layout.touching_pairs()}
        ways = {frozenset((way.start, way.end)) for way in site.ways}
        self._pairs = ways & touching - site.plan.blocked
        self._ways: defaultdict[str, list[Way]] = defaultdict(list)
        for way in site.ways:
            if way.ignores_height or frozenset((way.start, way.end)) in self._pairs:
                self._ways[way.start].append(way)
        self._levels = {name: site.levels(name) for name in site.plan.areas}
        self._lowest = {
            portal.upper: site.storeys(portal.upper)[0] for portal in site.portals
        }
        self._around: defaultdict[str, list[str]] = defaultdict(list)
        for start, end in map(sorted, touching & site.plan.connections.keys()):
            self._around[start].append(end)
            self._around[end].append(start)
        self._footing = Footing(site.plan, self._pairs, self._fixed_walls)
        self._motions = self._find_motions()

    @cached_property
    def walks(self) -> list[Walk]:
        """What has to be possible, unless a line on the way stops players.

        Without those through areas for which nothing moves them.
        """
        blocked = self._site.plan.blocked
        return [
            walk
            for walk in self._site.walks
            if blocked.isdisjoint(map(frozenset, walk.pairs))
            and self.stuck.keys().isdisjoint(walk.areas)
        ]

    @cached_property
    def stuck(self) -> Mapping[str, Owner]:
        """The areas that wait for an action which nothing on the map starts."""
        return {
            area: part
            for area, part in self._site.waiting.items()
            if not self._motions.get(area)
        }

    @cached_property
    def starts(self) -> tuple[str, ...]:
        """The areas of all players who start together."""
        return tuple(area for area, _ in self._starts)

    @cached_property
    def _starts(self) -> tuple[tuple[str, XY], ...]:
        found = ((self._area_at(start), start) for start in self._site.starts)
        return tuple((area, start) for area, start in found if area is not None)

    @cached_property
    def mode(self) -> ThingFlags:
        """The game played by the players who start together."""
        starts = {thing.number for thing in self._site.things if thing.is_start}
        if starts.intersection(PLAYER_STARTS[1:]):
            return ThingFlags.COOPERATIVE
        if starts == {ThingType.DEATHMATCH_START}:
            return ThingFlags.DEATHMATCH
        return ThingFlags.SINGLE

    @cached_property
    def by_skill(self) -> Mapping[ThingFlags, tuple[Findings, ...]]:
        """Play each distinct set of key placements through independently."""
        starts = [
            [self._footing.place_at(area, Point(xy))] for area, xy in self._starts
        ]
        return self._play(starts, self.mode)

    @cached_property
    def modes(self) -> tuple[ThingFlags, ...]:
        """The game of the players who start together, and that of player one alone.

        Deathmatch only counts on maps without other starts, as in `mode`.
        """
        return (self.mode, ThingFlags.SINGLE) if self._solo_starts else (self.mode,)

    @cached_property
    def _solo_starts(self) -> tuple[tuple[str, XY], ...]:
        """Where player one starts without the others of a cooperative game."""
        if self.mode != ThingFlags.COOPERATIVE:
            return ()
        return tuple(
            (area, (thing.x, thing.y))
            for thing in self._site.things
            if thing.number == ThingType.PLAYER1_START
            and (area := self._area_at((thing.x, thing.y)))
        )

    @cached_property
    def _solo(self) -> Mapping[ThingFlags, tuple[Findings, ...]]:
        if not self._solo_starts:
            return {}
        starts = [
            [self._footing.place_at(area, Point(xy))] for area, xy in self._solo_starts
        ]
        return self._play(starts, ThingFlags.SINGLE)

    def games(
        self, flags: Iterable[int]
    ) -> Iterator[tuple[ThingFlags, tuple[Findings, ...]]]:
        """Progress on each skill, also for player one alone if that game differs.

        It does if keys, or the things with these spawn flags, are not the same.
        """
        for skill, rounds in self.by_skill.items():
            yield skill | self.mode, rounds
        alone = self._solo if self._differs_alone(flags) else self._alone
        for skill, rounds in alone.items():
            yield skill | ThingFlags.SINGLE, rounds

    @cached_property
    def _alone(self) -> Mapping[ThingFlags, tuple[Findings, ...]]:
        """Player one alone on each skill, if the keys differ from cooperative mode.

        Otherwise a cooperative map may count on help, such as on plates.
        """
        differs = self._differs_alone(flags for _, _, flags in self._keys)
        return self._solo if differs else {}

    def _differs_alone(self, flags: Iterable[int]) -> bool:
        """Whether one of these things appears only with or only without others."""
        return any(
            appears(one, skill | ThingFlags.SINGLE) != appears(one, skill | self.mode)
            for one in flags
            for skill in SKILLS
        )

    @cached_property
    def _progress(self) -> tuple[tuple[Findings, ...], ...]:
        """The games that have to be finished, on each skill.

        Those of the players who start together, and of player one alone where
        the keys differ. Deathmatch has no way that players have to follow.
        """
        return (*self.by_skill.values(), *self._alone.values())

    @cached_property
    def reached(self) -> frozenset[str]:
        """The areas that players get to in every game that has to be finished."""
        return frozenset.intersection(*(game[-1].areas for game in self._progress))

    def _play(
        self, starts: Sequence[Sequence[Place]], mode: ThingFlags
    ) -> Mapping[ThingFlags, tuple[Findings, ...]]:
        played: dict[Keys, tuple[Findings, ...]] = {}
        games = {}
        for skill in SKILLS:
            keys = frozenset(
                (name, place)
                for name, place, flags in self._keys
                if appears(flags, skill | mode)
            )
            if keys not in played:
                played[keys] = tuple(self._rounds(starts, keys))
            games[skill] = played[keys]
        return games

    @cached_property
    def findings(self) -> Findings:
        """What players can count on finding on every skill."""
        return _common([game[-1] for game in self.by_skill.values()])

    def findings_without(self, condition: Condition) -> Findings:
        """What players find in a game in which nobody meets this condition."""
        games = [self.findings]
        if self._alone:
            games.append(_common([game[-1] for game in self._alone.values()]))
        return next(
            (
                found
                for found in games
                if not any(condition.holds(player, found) for player in found.players)
            ),
            games[0],
        )

    def player_outcomes(self, start: Tag) -> tuple[Exploration, ...]:
        """The findings on each skill, or none without a player start in an area.

        On cooperative maps with other keys alone, player one also plays alone.
        """
        thing = self._site.find_thing(start)
        if thing is None or not thing.is_start:
            return ()
        spot = thing.x, thing.y
        area = self._area_at(spot)
        if area is None:
            return ()
        if (
            thing.number == ThingType.DEATHMATCH_START
            and self.mode != ThingFlags.DEATHMATCH
        ):
            place = self._footing.place_at(area, Point(spot))
            games = self._play([[place]], ThingFlags.DEATHMATCH)
            return tuple(game[-1].players[0] for game in games.values())
        index = self._starts.index((area, spot))
        outcomes = tuple(game[-1].players[index] for game in self.by_skill.values())
        if self._alone and (area, spot) in self._solo_starts:
            index = self._solo_starts.index((area, spot))
            outcomes += tuple(game[-1].players[index] for game in self._alone.values())
        return outcomes

    def explore(self, area: str) -> frozenset[str]:
        """Where somebody alone in this area can go on every skill."""
        games = self._play([self._footing.places(area)], self.mode)
        return frozenset.intersection(*(game[-1].areas for game in games.values()))

    def rounds(self) -> Iterator[Findings]:
        """Progress shared by every skill, keeping the last round of shorter games."""
        games = self.by_skill.values()
        for step in range(max(map(len, games))):
            yield _common([game[min(step, len(game) - 1)] for game in games])

    def _rounds(
        self, starts: Sequence[Sequence[Place]], keys: Keys
    ) -> Iterator[Findings]:
        previous = None
        found = Findings(tuple(Exploration() for _ in starts), scripted=self._scripted)
        while found != previous:
            yield found
            previous = found
            players = tuple(
                self._explore(places, player, found, keys)
                for places, player in zip(starts, found.players, strict=True)
            )
            started = found.started | self._start(players, found)
            found = Findings(players, started, self._scripted)

    @cached_property
    def reachable(self) -> frozenset[str]:
        """The areas that players get to from any start if every condition holds."""
        spots = ((thing.x, thing.y) for thing in self._site.things if thing.is_start)
        starts = [
            self._footing.place_at(area, Point(spot))
            for spot in spots
            if (area := self._area_at(spot))
        ]
        graph = self._follow(starts, lambda _: True)
        return frozenset(spot.place.area for spot in graph)

    def exits(self, area: str) -> tuple[str, ...]:
        """The areas next to this one into which players can step at some moment."""
        found = [end.area for start, end in self.steps if start.area == area]
        return tuple(dict.fromkeys(found))

    @cached_property
    def floors(self) -> tuple[Floor, ...]:
        return tuple(
            Floor(area, number)
            for area, levels in self._levels.items()
            for number in range(len(levels))
        )

    @cached_property
    def steps(self) -> list[tuple[Floor, Floor]]:
        """From where to where players can step at some moment, without jumps."""
        levels = {name: self.levels(name) for name in self._levels}
        return [
            (start, Floor(way.end, number))
            for start in self.floors
            for way in self._ways[start.area]
            if frozenset((way.start, way.end)) in self._pairs
            for number, level in enumerate(levels[way.end])
            if way.ignores_height or can_step(levels[start.area][start.level], level)
        ]

    def floor(self, radius: float) -> Region:
        """Where something with this radius fits between the walls."""
        return self._footing.floor(radius)

    def levels(
        self,
        area: str,
        holds: Holds = lambda condition: True,
    ) -> tuple[Level, ...]:
        """The floors of an area, with everywhere that they get to.

        Only motions of which all needs hold are taken into account.
        """
        area = self._lowest.get(area, area)
        first, *others = self._levels[area]
        for motion in self._motions.get(area, ()):
            if all(map(holds, motion.needs)):
                neighbours = [self._levels[name][0] for name in self._around[area]]
                first = motion.how.apply(first, neighbours)
        return (first, *others)

    @property
    def motions(self) -> list[AreaMotion]:
        """How every area moves, because a part says so or an action does it."""
        return [motion for motions in self._motions.values() for motion in motions]

    def around(self, area: str) -> tuple[str, ...]:
        """The areas that are connected to this one."""
        return tuple(self._around[area])

    def is_open(self, needs: Iterable[Condition]) -> bool:
        """Whether some player meets all of these conditions in every game.

        That is on each skill, and also alone on cooperative maps with other keys.
        """
        needs = tuple(needs)
        return not needs or all(
            any(
                all(condition.holds(player, game[-1]) for condition in needs)
                for player in game[-1].players
            )
            for game in self._progress
        )

    def gets_to(self, starter: Starter) -> bool:
        """Whether some player gets to where an action starts in every game."""
        places = self._places_near(starter)
        return all(
            any(places & player.places for player in game[-1].players)
            for game in self._progress
        )

    @cached_property
    def traps(self) -> frozenset[str]:
        """The areas that players get to but from where no exit can be reached.

        Empty without an exit that is in reach.
        """
        starts = [
            self._footing.place_at(area, Point(start)) for area, start in self._starts
        ]
        graph = self._follow(starts, lambda condition: self.is_open((condition,)))
        exits = set().union(
            *(self._places_near(one) for one in self.starters if one.action.ends_map)
        )
        goals = [spot for spot in graph if spot.place in exits]
        saved = set(goals).union(*(nx.ancestors(graph, goal) for goal in goals))
        lost = graph.nodes - saved if goals else ()
        return frozenset(spot.place.area for spot in lost)

    @cached_property
    def _scripted(self) -> frozenset[Tag]:
        """The tags for which scripts may start an action."""
        tags = {config.tag for config in self._site.plan.areas.values()}.union(
            tag
            for motion in self._site.motions
            for condition in motion.needs
            for tag in condition.tags()
        )
        return frozenset(
            tag
            for tag in tags
            if tag and self._numbers.is_in_scripts(IdKind.SECTOR, tag)
        )

    @cached_property
    def starters(self) -> list[Starter]:
        """Every action of a line or thing."""
        return find_starters(self._site)

    @property
    def startable(self) -> frozenset[Tag]:
        """The tags for which something in the map starts an action."""
        return self._scripted.union(starter.action.tag for starter in self.starters)

    @property
    def _fixed_walls(self) -> list[Region]:
        """The solid blocks that nothing on the map moves."""
        moved = {
            name
            for _, action in self._site.actions
            for kind, name in action.ids
            if kind is IdKind.POLYOBJECT
        }
        return [
            block.outline
            for block in self._site.polyobjects
            if not block.action
            and block.name not in moved
            and not self._numbers.is_in_scripts(IdKind.POLYOBJECT, block.name)
        ]

    def _find_motions(self) -> Mapping[str, list[AreaMotion]]:
        """What parts state about their areas, and for the others what actions do."""
        motions = defaultdict(list)
        for motion in self._site.motions:
            motions[motion.area].append(motion)
        stated = frozenset(motions)
        for motion in self._motions_by_actions():
            if motion.area not in stated:
                motions[motion.area].append(motion)
        return motions

    def _motions_by_actions(self) -> Iterator[AreaMotion]:
        owners = self._site.owners
        tagged = defaultdict(list)
        for name, config in self._site.plan.areas.items():
            tagged[config.tag].append(name)
        for starter in self.starters:
            how = find_motion(starter.action, starter.repeats)
            if how is None:
                continue
            needs, areas = starter.needs, [starter.beyond] if starter.beyond else []
            if tag := starter.action.tag:
                needs, areas = (*needs, Started(tag, starter.action)), tagged[tag]
            for area in areas:
                yield AreaMotion(owners[area], area, how, needs)
        for tag in self._scripted:
            for area in tagged[tag]:
                yield AreaMotion(owners[area], area, MovesAnywhere(), (Started(tag),))

    def _explore(
        self, starts: Sequence[Place], player: Exploration, found: Findings, keys: Keys
    ) -> Exploration:
        graph = self._follow(starts, lambda condition: condition.holds(player, found))
        places = frozenset(spot.place for spot in graph)
        taken = frozenset(name for name, place in keys if place in places)
        return Exploration(frozenset(place.area for place in places), taken, places)

    def _follow(self, starts: Iterable[Place], holds: Holds) -> nx.DiGraph:
        """Every spot that can be reached, with the steps between them."""
        moving = {
            area: self.levels(area, holds) for area in (*self._motions, *self._lowest)
        }
        levels = self._levels | moving
        graph = nx.DiGraph()
        waiting = [Spot(place) for place in starts]
        graph.add_nodes_from(waiting)
        while waiting:
            spot = waiting.pop()
            for step in self._next_spots(spot, levels, holds):
                if step not in graph:
                    waiting.append(step)
                graph.add_edge(spot, step)
        return graph

    def _next_spots(
        self, spot: Spot, levels: Mapping[str, tuple[Level, ...]], holds: Holds
    ) -> Iterator[Spot]:
        for way in self._ways[spot.place.area]:
            if not all(map(holds, way.needs)):
                continue
            own = levels[way.start][spot.level]
            places = (
                self._footing.places(way.end)
                if way.ignores_height
                else self._footing.across(spot.place, way.end)
            )
            for number, level in enumerate(levels[way.end]):
                if way.ignores_height or can_step(own, level):
                    yield from (Spot(place, number) for place in places)

    def _places_near(self, starter: Starter) -> set[Place]:
        return self._footing.places_near(starter.area, starter.where)

    def _start(self, players: Iterable[Exploration], found: Findings) -> set[Action]:
        """The actions for a tag that one of the players can start."""
        return {
            starter.action
            for starter in self.starters
            if starter.action.tag
            for player in players
            if self._places_near(starter) & player.places
            and all(condition.holds(player, found) for condition in starter.needs)
        }

    @cached_property
    def _keys(self) -> list[tuple[str, Place, int]]:
        """The class name, place and spawn flags of every key."""
        return [
            (thing.actor.name, self._place_of(thing, area), thing.flags)
            for thing in self._site.things
            if thing.actor.item == "Key" and (area := self._area_at((thing.x, thing.y)))
        ]

    def _place_of(self, thing: PlacedThing, area: str) -> Place:
        return self._footing.place_at(area, Point(thing.x, thing.y))

    def _area_at(self, spot: XY) -> str | None:
        return self._site.plan.layout.area_at(*spot)


def _common(games: Sequence[Findings]) -> Findings:
    """Summarize completed rounds without using their shared keys to open doors."""
    if all(game is games[0] for game in games):
        return games[0]
    players = tuple(
        Exploration(
            frozenset.intersection(*(one.areas for one in outcomes)),
            frozenset.intersection(*(one.keys for one in outcomes)),
            frozenset.intersection(*(one.places for one in outcomes)),
        )
        for outcomes in zip(*(game.players for game in games), strict=True)
    )
    started = frozenset.intersection(*(game.started for game in games))
    return Findings(players, started, games[0].scripted)

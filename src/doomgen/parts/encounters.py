"""Monsters, and what players need to beat them."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

import numpy as np

from doomgen.algorithms.randomness import stable_rng
from doomgen.algorithms.sampling import DartThrowing, Sampling
from doomgen.construction.areas import Name, Names, ThingKind, names_in
from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import SKILLS, Movement
from doomgen.construction.site import Site
from doomgen.construction.state import SiteState
from doomgen.construction.statements import PlacedThing
from doomgen.defaults import SPOT_SPACING
from doomgen.engine.limits import Count, Distance, Factor
from doomgen.engine.tables import SUPPLIES, WEAPONS
from doomgen.engine.things import ALL_SKILLS, ThingFlags, appears
from doomgen.parts.base import Part, Turn
from doomgen.parts.things import ScatteredThings
from doomgen.placement.arsenal import ARMS, Arsenal
from doomgen.placement.route import Route
from doomgen.problems import UnknownName
from doomgen.storage import InvalidValue

HEALTH_ITEMS = ("Medikit", "Stimpack")


@dataclass(frozen=True)
class EnoughAmmo(Part):
    """States that players find enough ammo for all monsters.

    This also has to be true before each locked door and on every skill. Players
    who start together share their ammo. Player one also needs enough alone if
    keys, weapons, ammo or monsters differ between single-player and cooperative
    games. Deathmatch only counts on maps without other starts. Things that
    scripts create do not count.
    """

    factor: Factor = 1
    """How many times the ammo that is needed if every shot hits."""

    def check(self, site: FinishedSite, movement: Movement) -> None:
        _check_ammo(self, self.factor, site, movement)


@dataclass(frozen=True)
class Encounters(Part):
    """Fills rooms with monsters, and with the weapons, ammo and health to win.

    Monsters get stronger on the way to the exit. The weapons and
    the ammo for a room are in the room that players come from.
    """

    count: Count = 10
    """How many monsters there are."""
    monsters: tuple[ThingKind, ...] = ("ZOMBIEMAN", "SHOTGUN_GUY", "IMP", "DEMON")
    """Those with more health are closer to the goal."""
    weapons: tuple[ThingKind, ...] = ("SHOTGUN",)
    """The first one is where players start, and the others follow on the way."""
    areas: Names = ()
    """Where monsters are; without any, in all rooms but those of the players."""
    goal: Name | None = None
    """An area or a thing with the strongest monsters near it; the exit by default."""
    ammo: Factor = field(default=2, kw_only=True)
    """How many times the ammo that is needed if every shot hits."""
    healing: Factor = field(default=0.2, kw_only=True)
    """Health to find for every point of health of the monsters."""
    spacing: Distance = field(default=SPOT_SPACING, kw_only=True)
    sampling: Sampling = field(default=DartThrowing(), kw_only=True)
    """The algorithm that picks the spots."""

    def __post_init__(self) -> None:
        super().__post_init__()
        if not self.monsters:
            raise InvalidValue(("monsters", "needs at least one"))

    @property
    def turn(self) -> Turn:
        return Turn.AFTER_KEYS

    def populate(self, site: Site) -> None:
        areas = site.find_areas(self, self.areas)
        if not self._knows_kinds(site) or (self.areas and not areas):
            return
        movement = site.movement
        if not movement.starts:
            site.error(self, "nobody starts on the map", "Add a PLAYER1_START.")
            return
        try:
            route = Route(site, movement, self.goal)
        except UnknownName as error:
            site.error(self, error.message, error.hint)
            return
        others = [name for name in route.rooms if name not in movement.starts]
        rng = stable_rng(site.seed, "encounters", self.count, *names_in(self.areas))
        self._place_monsters(site, areas or others or route.rooms, route, rng)
        self._place_supplies(site, route, rng)

    def check(self, site: FinishedSite, movement: Movement) -> None:
        if self.ammo >= 1:
            _check_ammo(self, 1, site, movement)

    def _knows_kinds(self, site: Site) -> bool:
        """Whether all `monsters` are monsters and all `weapons` are weapons.

        Reports those that are not.
        """
        monsters = {kind: site.find_actor(self, kind) for kind in self.monsters}
        weapons = {kind: site.find_actor(self, kind) for kind in self.weapons}
        wrong = [
            f"{kind} is not a monster"
            for kind, actor in monsters.items()
            if actor and not actor.is_monster
        ] + [
            f"{kind} is not a weapon with ammo"
            for kind, actor in weapons.items()
            if actor and actor.name not in WEAPONS
        ]
        for message in wrong:
            site.error(self, message)
        return None not in (*monsters.values(), *weapons.values()) and not wrong

    def _place_monsters(
        self, site: Site, rooms: Sequence[str], route: Route, rng: np.random.Generator
    ) -> None:
        """Large rooms get more of them, and those near the goal stronger ones."""
        find = site.resources.things.find
        kinds = sorted(self.monsters, key=lambda kind: find(kind).health)
        sizes = np.array([site.plan.region(room).area for room in rooms])
        found: Counter[tuple[str, str | int]] = Counter()
        for index in rng.choice(len(rooms), self.count, p=sizes / sizes.sum()):
            rank = route.progress(rooms[index]) * (len(kinds) - 1) + rng.uniform(-1, 1)
            kind = kinds[round(min(max(rank, 0), len(kinds) - 1))]
            found[rooms[index], kind] += 1
        placed = sum(
            self._place(site, room, kind, count, rng)
            for (room, kind), count in found.items()
        )
        if placed < self.count:
            site.warn(self, f"found room for only {placed} of {self.count} monsters")

    def _place_supplies(
        self, site: Site, route: Route, rng: np.random.Generator
    ) -> None:
        """Put weapons and ammo for each room into the room before it.

        Health goes into the room itself.
        """
        rooms = route.rooms
        things = _find_things(site)
        games = [skill | mode for mode in site.movement.modes for skill in SKILLS]
        health = {
            room: max(
                _health(thing for thing in things[room] if appears(thing.flags, game))
                for game in games
            )
            for room in rooms
        }
        arsenal = Arsenal()
        weapons = [*self.weapons]
        needed = healing = 0.0
        for number, room in enumerate(rooms):
            before = route.before(room)
            for seen in (rooms[max(number - 1, 0)], before):
                for thing in things.pop(seen, ()):
                    if all(appears(thing.flags, game) for game in games):
                        arsenal.add(thing.actor.name)
            wanted = math.ceil((number + 1) * len(self.weapons) / len(rooms))
            while len(self.weapons) - len(weapons) < wanted:
                self._supply(site, before, weapons.pop(0), 1, arsenal, rng)
            needed += self.ammo * health[room]
            for item, count in _choose_ammo(arsenal, needed, rng).items():
                self._supply(site, before, item, count, arsenal, rng)
            healing += self.healing * health[room]
            for item in HEALTH_ITEMS:
                count = int(healing // SUPPLIES[item].amount)
                healing -= count * SUPPLIES[item].amount
                self._supply(site, room, item, count, arsenal, rng)

    def _supply(
        self,
        site: Site,
        room: str,
        kind: str | int,
        count: int,
        arsenal: Arsenal,
        rng: np.random.Generator,
    ) -> None:
        """Place items that players pick up."""
        if actor := site.find_actor(self, kind):
            placed = self._place(site, room, kind, count, rng)
            arsenal.add(actor.name, placed)

    def _place(
        self,
        site: Site,
        room: str,
        kind: str | int,
        count: int,
        rng: np.random.Generator,
    ) -> int:
        """Place things as far as there is room; returns how many there are."""
        if not count:
            return 0
        things = ScatteredThings(
            kind, room, count, spacing=self.spacing, sampling=self.sampling
        )
        return things.scatter(self, site, [room], rng)


def _choose_ammo(
    arsenal: Arsenal, needed: float, rng: np.random.Generator
) -> Counter[str]:
    """Items until there is enough ammo for the damage that is needed."""
    plan = arsenal.copy()
    chosen: Counter[str] = Counter()
    while (damage := plan.damage) < needed:
        missing = needed - damage
        items = [*plan.useful_ammo().values()]
        sizes = items[rng.integers(len(items))]
        fitting = [item for item in sizes if item[1] <= missing] or sizes[-1:]
        name, _ = fitting[0]
        while plan.damage == damage:
            plan.add(name)
            chosen[name] += 1
    return chosen


def _check_ammo(
    part: Part, factor: float, site: FinishedSite, movement: Movement
) -> None:
    """Report if players cannot shoot all monsters that they meet up to a door."""
    fight = [
        thing.flags
        for thing in site.things
        if thing.actor.name in ARMS or _health([thing])
    ]
    for game, rounds in movement.games(fight):
        things = _find_things(site, game)
        for findings in rounds:
            met = [thing for area in findings.areas for thing in things[area]]
            damage = Arsenal(thing.actor.name for thing in met).damage
            needed = factor * _health(met)
            if damage < needed:
                site.error(
                    part,
                    f"there is ammo for only {damage:g} of {needed:g} damage in the "
                    f"{len(findings.areas)} areas that players reach first",
                    "Add ammo there, or remove monsters.",
                )
                return


def _find_things(
    site: SiteState, game: ThingFlags = ALL_SKILLS
) -> defaultdict[str, list[PlacedThing]]:
    """Things that spawn in this game, by area."""
    found = defaultdict(list)
    for thing in site.things:
        area = site.plan.layout.area_at(thing.x, thing.y)
        if area and appears(thing.flags, game):
            found[area].append(thing)
    return found


def _health(things: Iterable[PlacedThing]) -> int:
    """That of all monsters which players have to fight."""
    return sum(
        thing.actor.health
        for thing in things
        if thing.actor.is_monster and not thing.flags & ThingFlags.FRIENDLY
    )

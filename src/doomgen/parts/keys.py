"""Keys for locked doors."""

from __future__ import annotations

from dataclasses import dataclass

from doomgen.algorithms.randomness import stable_rng
from doomgen.construction.areas import Names, names_in
from doomgen.construction.site import Site
from doomgen.engine.locks import Lock, use_name
from doomgen.engine.names import actors
from doomgen.parts.base import Turn
from doomgen.parts.things import Spread


@dataclass(frozen=True)
class Key(Spread):
    """Hides a key where players can get it before they open its doors.

    Keys are hidden one after the other, so one may lie behind the door of
    another that comes before it.
    """

    kind: str | int
    """A kind of thing, or a `Lock` for a key that opens it."""
    areas: Names = ()
    """Where it can be; without any, in every area that players should reach."""

    def __post_init__(self) -> None:
        object.__setattr__(self, "kind", use_name(self.kind))
        super().__post_init__()

    @property
    def turn(self) -> Turn:
        return Turn.AFTER_STARTS

    def populate(self, site: Site) -> None:
        lock = Lock.__members__.get(str(self.kind))
        kind = lock.keys[0] if lock and lock.keys else self.kind
        number = site.find_number(self, kind)
        areas = site.find_areas(self, self.areas)
        if number is None or (self.areas and not areas):
            return
        actor = site.resources.things.actor(number)
        if actor.item != "Key":
            hint = f"The keys are {', '.join(actors('Key'))}."
            site.error(self, "is not a key", hint)
            return
        rng = stable_rng(site.seed, "key", number, *names_in(self.areas))
        choices = self._choices(site, areas)
        for index in rng.permutation(len(choices)):
            for x, y in self.find_spots(site, [choices[index]], 1, actor.radius, rng):
                site.place(self, kind, x, y)
                return
        hint = "Players have to get there without the key."
        site.error(self, "there is no area to hide it in", hint)

    def _choices(self, site: Site, areas: tuple[str, ...]) -> list[str]:
        """Areas to hide it in, without the starting area if there are others."""
        movement = site.movement
        names = areas or [area.name for area in site.areas if area.must_reach]
        choices = [name for name in names if name in movement.findings.areas]
        return [name for name in choices if name not in movement.starts] or choices

    def __str__(self) -> str:
        return f"Key {self.kind}"

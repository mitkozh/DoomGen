"""Monsters that keep moving."""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import pairwise

from doomgen.construction.areas import Point, ThingKind
from doomgen.construction.numbers import script_constant
from doomgen.construction.site import Site
from doomgen.engine.actions import IdKind
from doomgen.engine.limits import Number
from doomgen.engine.things import ALL_SKILLS, ThingFlags, ThingType
from doomgen.parts.base import Named
from doomgen.scripts.acs import ScriptType
from doomgen.storage import InvalidValue


@dataclass(frozen=True)
class Patrol(Named):
    """A monster that walks from point to point until it notices a player.

    After the last point, it returns to the first one. It walks straight ahead, so
    nothing should be in between. Scripts find it by its name.
    """

    kind: ThingKind
    points: tuple[Point, ...]
    pause: Number = 0
    """Seconds that it waits at every point."""
    flags: ThingFlags = ALL_SKILLS

    def __post_init__(self) -> None:
        super().__post_init__()
        if len(self.points) < 2:
            raise InvalidValue(("points", "needs at least two"))

    def shape(self, site: Site) -> None:
        names = [f"{self.name}/{number}" for number in range(1, len(self.points) + 1)]
        for (name, following), point in zip(
            pairwise([*names, names[0]]), self.points, strict=True
        ):
            args = following, self.pause
            site.place(self, ThingType.PATROL_POINT, *point, tid=name, args=args)
        (x, y), (goal_x, goal_y), *_ = self.points
        angle = round(math.degrees(math.atan2(goal_y - y, goal_x - x))) % 360
        site.place(self, self.kind, x, y, angle=angle, flags=self.flags, tid=self.name)
        monster, goal = (
            script_constant(IdKind.THING, name) for name in (self.name, names[1])
        )
        code = f"Thing_SetGoal({monster}, {goal}, 0, 0);"
        site.scripts.add_script(ScriptType.OPEN, code)

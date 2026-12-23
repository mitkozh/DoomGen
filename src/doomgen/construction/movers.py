"""Where the actions of the engine move floors and ceilings.

Most of them have a name that says it, such as `Floor_LowerToNearest`. The others do
the same as one or two of those.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

from doomgen.construction.motions import Heights, Level, Motion, MovesAnywhere
from doomgen.engine.actions import Action
from doomgen.engine.limits import MAP_MAX_COORD, MAP_MIN_COORD

_GROUPS = {
    "Ceiling",
    "Door",
    "Elevator",
    "Floor",
    "FloorAndCeiling",
    "Generic",
    "Pillar",
    "Plat",
    "Stairs",
}
_AT_REST = re.compile(r"\w*Stop|Transfer\w+")
"""What only stops an area, or changes how its floor looks."""
_CRUSHES = re.compile(r"(Ceiling_(Crush|LowerAndCrush)|Generic_Crusher)\w*")
_OPENS = ("Ceiling_RaiseToLowest",)
_SAME_AS: Mapping[str, tuple[str, ...]] = {
    "Door_Close": ("Ceiling_LowerToFloor",),
    "Door_CloseWaitOpen": ("Ceiling_LowerToFloor",),
    "Door_LockedRaise": _OPENS,
    "Door_Open": _OPENS,
    "Door_Raise": _OPENS,
    "Floor_RaiseAndCrush": ("Floor_RaiseToCeiling",),
    "Floor_RaiseAndCrushDoom": ("Floor_RaiseToLowestCeiling",),
    "FloorAndCeiling_LowerByValue": ("Floor_LowerByValue", "Ceiling_LowerByValue"),
    "FloorAndCeiling_LowerRaise": ("Floor_LowerToLowest", "Ceiling_RaiseToHighest"),
    "FloorAndCeiling_RaiseByValue": ("Floor_RaiseByValue", "Ceiling_RaiseByValue"),
    "Plat_DownByValue": ("Floor_LowerByValueTimes8",),
    "Plat_DownWaitUpStay": ("Floor_LowerToLowest",),
    "Plat_DownWaitUpStayLip": ("Floor_LowerToLowest",),
    "Plat_PerpetualRaise": ("Floor_LowerToLowest", "Floor_RaiseToHighest"),
    "Plat_PerpetualRaiseLip": ("Floor_LowerToLowest", "Floor_RaiseToHighest"),
    "Plat_RaiseAndStayTx0": ("Floor_RaiseToNearest",),
    "Plat_ToggleCeiling": ("Floor_RaiseToCeiling",),
    "Plat_UpByValue": ("Floor_RaiseByValueTimes8",),
    "Plat_UpByValueStayTx": ("Floor_RaiseByValueTimes8",),
    "Plat_UpNearestWaitDownStay": ("Floor_RaiseToNearest",),
    "Plat_UpWaitDownStay": ("Floor_RaiseToHighest",),
}
_ELEVATOR = re.compile(r"Elevator_(Lower|Raise)ToNearest")
_MOVE = re.compile(
    r"(?P<surface>Floor|Ceiling)_(?P<way>Lower|Raise|Move)"
    r"(?:To(?P<target>[A-Z]\w*?)|ByValue|(?P<instant>Instant))"
    r"(?P<times>Times8)?(?:TxTy)?"
)

Find = Callable[[Level, Sequence[Level]], float]


def _floor(level: Level) -> float:
    return level.floor.lowest


def _ceiling(level: Level) -> float:
    return level.ceiling


_TARGETS: Mapping[str, Find] = {
    "Ceiling": lambda level, around: level.ceiling,
    "Floor": lambda level, around: level.floor.highest,
    "HighestFloor": lambda level, around: max(map(_floor, around)),
    "LowestCeiling": lambda level, around: min(map(_ceiling, around)),
}
"""Heights that mean the same for floors and ceilings."""


@dataclass(frozen=True)
class Travels(Motion):
    """A floor or a ceiling goes to a height that depends on the areas around it."""

    surface: str
    way: str
    target: str

    def apply(self, level: Level, neighbours: Sequence[Level]) -> Level:
        if not neighbours:
            return level
        if self.target in _TARGETS:
            return _reach(level, self.surface, _TARGETS[self.target](level, neighbours))
        measure = _floor if self.surface == "Floor" else _ceiling
        heights = [measure(neighbour) for neighbour in neighbours]
        if self.target == "Nearest":
            own = measure(level)
            if self.way == "Lower":
                found = max((h for h in heights if h < own), default=own)
            else:
                found = min((h for h in heights if h > own), default=own)
            return _reach(level, self.surface, found)
        pick = min if self.target == "Lowest" else max
        return _reach(level, self.surface, pick(heights))


@dataclass(frozen=True)
class Shifts(Motion):
    """A floor or a ceiling moves by a distance, once or again and again."""

    surface: str
    distance: float
    repeats: bool = False

    def apply(self, level: Level, neighbours: Sequence[Level]) -> Level:
        ends = [level.ceiling]
        if self.surface == "Floor":
            ends = [level.floor.lowest, level.floor.highest]
        for end in ends:
            level = _reach(level, self.surface, self._move(end))
        return level

    def _move(self, height: float) -> float:
        if self.repeats:
            return MAP_MIN_COORD if self.distance < 0 else MAP_MAX_COORD
        return height + self.distance


@dataclass(frozen=True)
class Goes(Motion):
    """A floor or a ceiling goes to one height."""

    surface: str
    height: float

    def apply(self, level: Level, neighbours: Sequence[Level]) -> Level:
        return _reach(level, self.surface, self.height)


@dataclass(frozen=True)
class Carries(Motion):
    """The ceiling moves along with the floor."""

    floor: Motion

    def apply(self, level: Level, neighbours: Sequence[Level]) -> Level:
        moved = self.floor.apply(level, neighbours)
        rise = moved.floor.highest - level.floor.highest
        return replace(moved, ceiling=level.ceiling + rise)


@dataclass(frozen=True)
class Together(Motion):
    """Several motions of the same action."""

    motions: tuple[Motion, ...]

    def apply(self, level: Level, neighbours: Sequence[Level]) -> Level:
        for motion in self.motions:
            level = motion.apply(level, neighbours)
        return level


def find_motion(action: Action, repeats: bool = False) -> Motion | None:
    """What an action does to the areas it affects, or None if they stay in place."""
    group, _, kind = action.name.partition("_")
    if group not in _GROUPS or _AT_REST.fullmatch(kind):
        return None
    if _CRUSHES.fullmatch(action.name):
        return Together(())
    if way := _ELEVATOR.fullmatch(action.name):
        return Carries(Travels("Floor", way[1], "Nearest"))
    motions = [
        _read(name, action, repeats)
        for name in _SAME_AS.get(action.name, (action.name,))
    ]
    known = tuple(motion for motion in motions if motion)
    if len(known) < len(motions):
        return MovesAnywhere()
    return known[0] if len(known) == 1 else Together(known)


def _read(name: str, action: Action, repeats: bool) -> Motion | None:
    """The motion that a name describes, with the height from an action."""
    move = _MOVE.fullmatch(name)
    if move is None:
        return None
    surface, way, target = move["surface"], move["way"], move["target"]
    options = action.options()
    height = options.get("height", 0) * (8 if move["times"] or move["instant"] else 1)
    if way == "Move":
        return Goes(surface, -height if options["negative"] else height)
    if target is None:
        return Shifts(surface, -height if way == "Lower" else height, repeats)
    known = {*_TARGETS, "Highest", "Lowest", "Nearest"}
    return Travels(surface, way, target) if target in known else None


def _reach(level: Level, surface: str, height: float) -> Level:
    """The level once its floor or its ceiling also gets to a height."""
    if surface == "Ceiling":
        return replace(level, ceiling=max(level.ceiling, height))
    floor = Heights(min(level.floor.lowest, height), max(level.floor.highest, height))
    return replace(level, floor=floor)

"""The names that maps can use, for language models and editors."""

from __future__ import annotations

from typing import Literal

from doomgen.engine.tables import FLATS, TEXTURES
from doomgen.engine.things import ENGINE_THINGS, ThingType


def textures(place: Literal["floor", "wall"]) -> list[str]:
    """The textures made for floors and ceilings, or those for walls."""
    return sorted(FLATS if place == "floor" else TEXTURES)


def actors(group: str) -> list[str]:
    """The kinds of things in a group: `Monster`, or items such as `Key` or `Weapon`."""
    found = {thing.name: ENGINE_THINGS.actor(thing) for thing in ThingType}
    names = [name for name, actor in found.items() if actor.group == group]
    if not names:
        groups = sorted({actor.group for actor in found.values()} - {""})
        raise ValueError(f"unknown group {group!r}; there are {', '.join(groups)}")
    return names

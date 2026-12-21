"""Doom maps from code: describe the parts, and get a checked, playable WAD."""

__version__ = "0.2.0"

from doomgen.engine.names import actors, textures
from doomgen.engine.things import (
    BOSS_ENEMIES,
    EASY_ENEMIES,
    HARD_ENEMIES,
    MEDIUM_ENEMIES,
    ThingFlags,
    ThingType,
)
from doomgen.problems import MapBuildError, MapWarning, Problem
from doomgen.storage import InvalidValue

__all__ = [
    "textures",
    "actors",
    "ThingType",
    "ThingFlags",
    "EASY_ENEMIES",
    "MEDIUM_ENEMIES",
    "HARD_ENEMIES",
    "BOSS_ENEMIES",
    "Problem",
    "MapBuildError",
    "InvalidValue",
    "MapWarning",
]

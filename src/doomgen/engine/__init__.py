"""Facts about the Doom engine, read from ZDoom and Freedoom, and names for them."""

from doomgen.engine.actions import Action, Activation, Trigger
from doomgen.engine.decorate import Actor
from doomgen.engine.engines import Engine
from doomgen.engine.locks import Lock
from doomgen.engine.specials import LinedefFlags, SectorSpecial
from doomgen.engine.tables import (
    ACTIONS,
    ACTIVATIONS,
    ACTORS,
    FLAGS,
    FLATS,
    LIMITS,
    LINE_TYPES,
    LOCKS,
    PLAYER,
    SCRIPT_EVENTS,
    SECTOR_TYPES,
    SKILLS,
    TEXT_FIELDS,
    TEXT_KEYS,
    TEXTURES,
    THINGS,
    ActionType,
    LineType,
    SectorType,
    Skill,
    Texture,
)
from doomgen.engine.things import ThingCatalog, ThingFlags, ThingType

__all__ = [
    "Action",
    "Activation",
    "Trigger",
    "Engine",
    "Lock",
    "ThingType",
    "ThingCatalog",
    "ThingFlags",
    "LinedefFlags",
    "SectorSpecial",
    "ActionType",
    "Actor",
    "LineType",
    "SectorType",
    "Skill",
    "Texture",
    "ACTORS",
    "PLAYER",
    "LINE_TYPES",
    "SECTOR_TYPES",
    "ACTIONS",
    "ACTIVATIONS",
    "LIMITS",
    "SCRIPT_EVENTS",
    "FLAGS",
    "TEXT_FIELDS",
    "TEXT_KEYS",
    "THINGS",
    "TEXTURES",
    "FLATS",
    "LOCKS",
    "SKILLS",
]

"""Tables written by `scripts/extract_engine_data.py`."""

from __future__ import annotations

import csv
from collections.abc import Mapping
from dataclasses import dataclass, replace
from importlib.resources import files
from itertools import chain

from doomgen.engine.decorate import Actor

_DATA = files("doomgen.engine") / "data"


@dataclass(frozen=True)
class ActionType:
    """Number and parameters of an action.

    Only GZDoom has those after the first `zdoom_count`, or the whole action if that
    is None.
    """

    number: int
    parameters: tuple[str, ...]
    zdoom_count: int | None


@dataclass(frozen=True)
class LineType:
    """What a linedef type does, in the terms of maps in Hexen format.

    `arguments` are numbers, or `tag` for the tag of the line.
    """

    action: str
    flags: int
    arguments: tuple[str, ...]


@dataclass(frozen=True)
class BitRule:
    """What some bits of a line type stand for: a `value` for `flags` or `arg2`."""

    target: str
    mask: int
    values: Mapping[int, int]


@dataclass(frozen=True)
class GeneralizedType:
    """Line types of Boom whose bits each choose a detail of the same action."""

    action: str
    rules: tuple[BitRule, ...]


@dataclass(frozen=True)
class GeneralizedTrigger:
    """What starts a line type whose lowest bits are the number of this trigger."""

    activation: str
    repeats: bool
    is_behind_line: bool
    """Whether it is for the area behind the line and not for those with the tag."""


@dataclass(frozen=True)
class GenericAction:
    """How an action is written as a generic one, such as `Generic_Floor`.

    `kind` and `direction` are what differs between those with the same generic one.
    """

    name: str
    kind: int
    direction: int


@dataclass(frozen=True)
class EngineLimits:
    """What an engine without ZDoom's additions knows, by the numbers in maps."""

    line_types: frozenset[int]
    things: frozenset[int]
    sector_types: frozenset[int]
    thing_flags: int


@dataclass(frozen=True)
class SectorType:
    """A sector type and its number in maps in Hexen format.

    Types that do nothing but damage players say how much, and after how many
    tics it happens again.
    """

    name: str
    special: int
    damage: int
    interval: int
    allows_bits: bool
    """Whether Boom's bits can add to it."""


@dataclass(frozen=True)
class Skill:
    """A difficulty level; the factors are for damage taken and ammo found."""

    name: str
    damage: float
    ammo: float
    has_fast_monsters: bool
    has_respawning_monsters: bool


@dataclass(frozen=True)
class Texture:
    """Size of a wall texture."""

    width: int
    height: int


@dataclass(frozen=True)
class Weapon:
    """A weapon with the kind of its ammo.

    It comes with some of it, `given`, and every shot takes what is `used`. The
    `damage` of a shot is the average if all of it hits, without explosions.
    """

    ammo: str
    given: int
    used: int
    damage: float


@dataclass(frozen=True)
class Supply:
    """An item that gives an `amount` of some kind of ammo, or of `Health`."""

    kind: str
    amount: int


def _read_rows(name: str) -> csv.DictReader[str]:
    return csv.DictReader((_DATA / name).read_text("utf-8").splitlines())


def _read_actors() -> dict[str, Actor]:
    return {
        row["name"]: Actor(
            row["name"],
            row["parent"],
            row["item"],
            _number(row["radius"]),
            _number(row["height"]),
            _number(row["step_height"]),
            int(row["health"]),
            _number(row["speed"]),
            frozenset(row["flags"].split()),
        )
        for row in _read_rows("actors.csv")
    }


def _number(text: str) -> float:
    """A whole number if possible, as these are also shown in messages."""
    value = float(text)
    return int(value) if value.is_integer() else value


def _read_line_types() -> dict[int, LineType]:
    return {
        int(row["number"]): LineType(
            row["action"],
            int(row["flags"]),
            tuple(row["arguments"].split()),
        )
        for row in _read_rows("line_types.csv")
    }


def _read_actions() -> dict[str, ActionType]:
    actions: dict[str, ActionType] = {}
    for row in _read_rows("actions.csv"):
        parameters = tuple(row["parameters"].split())
        if row["engine"] == "zdoom":
            known: int | None = len(parameters)
        else:
            old = actions.get(row["name"])
            known = old.zdoom_count if old else None
        actions[row["name"]] = ActionType(int(row["number"]), parameters, known)
    return actions


def _read_generalized_types() -> dict[range, GeneralizedType]:
    found: dict[range, GeneralizedType] = {}
    for row in _read_rows("generalized_types.csv"):
        numbers = range(int(row["first"]), int(row["last"]) + 1)
        pairs = [pair.split(":") for pair in row["values"].split()]
        rule = BitRule(
            row["target"],
            int(row["mask"]),
            {int(bits): int(value) for bits, value in pairs},
        )
        known = found.get(numbers, GeneralizedType(row["action"], ()))
        found[numbers] = replace(known, rules=(*known.rules, rule))
    return found


def _read_ranges(text: str) -> frozenset[int]:
    """Numbers in which `3-5` stands for 3, 4 and 5."""
    ends = [tuple(map(int, part.split("-"))) for part in text.split()]
    return frozenset(chain.from_iterable(range(e[0], e[-1] + 1) for e in ends))


def _read_names(kind: str) -> dict[str, int]:
    return {
        row["name"]: int(row["number"])
        for row in _read_rows("names.csv")
        if row["kind"] == kind
    }


ACTORS = _read_actors()
"""Actors by class name."""

PLAYER = ACTORS["DoomPlayer"]

WEAPONS = {
    row["name"]: Weapon(
        row["ammo"], int(row["given"]), int(row["used"]), float(row["damage"])
    )
    for row in _read_rows("weapons.csv")
}
"""Weapons that need ammo, by class name."""

SUPPLIES = {
    row["name"]: Supply(row["kind"], int(row["amount"]))
    for row in _read_rows("supplies.csv")
}
"""Ammo and health by class name."""

START_ITEMS = {row["name"]: int(row["amount"]) for row in _read_rows("start_items.csv")}
"""What every player has at the start."""

LINE_TYPES = _read_line_types()
"""Linedef types by number, for maps in Doom format."""

GENERALIZED_TYPES = _read_generalized_types()
"""Line types that only Boom and later engines have, by the numbers they take."""

GENERALIZED_TRIGGERS = tuple(
    GeneralizedTrigger(
        row["activation"], row["repeats"] == "1", row["is_behind_line"] == "1"
    )
    for row in _read_rows("generalized_triggers.csv")
)
"""Triggers by the lowest bits of these line types."""

GENERIC_ACTIONS = {
    row["name"]: GenericAction(row["generic"], int(row["kind"]), int(row["direction"]))
    for row in _read_rows("generic_actions.csv")
}
"""Generic forms by the name of the action."""

SECTOR_TYPES = {
    int(row["number"]): SectorType(
        row["name"],
        int(row["special"]),
        int(row["damage"]),
        int(row["interval"]),
        row["allows_bits"] == "1",
    )
    for row in _read_rows("sector_types.csv")
}
"""Sector types by number, as in `doomgen.engine.specials.SectorSpecial`."""

SECTOR_BITS = {
    int(row["mask"]): int(row["factor"]) for row in _read_rows("sector_bits.csv")
}
"""What to multiply the bits of a sector type with for maps in Hexen format."""

SECTOR_DAMAGE = {
    int(row["bits"]): int(row["damage"]) for row in _read_rows("sector_damage.csv")
}
"""Damage by the bits of a sector type that add it."""

ACTIONS = _read_actions()
"""Actions in Hexen format and scripts by name, such as `Door_Raise`."""

ACTIVATIONS = _read_names("activation")
"""Numbers of what can start the action of a line."""

LIMITS = _read_names("limit")
"""Numbers by the names of constants in the engine."""

ARGUMENTS = _read_names("argument")
"""Numbers with a meaning of their own among the arguments of actions."""

SCRIPT_EVENTS = _read_names("script event")
"""Numbers of what can start a script."""

FLAGS = _read_names("flag")
"""Bits of line flags (`ML_`), thing flags (`MTF_`) and Doom format's own (`BTF_`)."""

TEXT_KEYS = {row["flag"]: row["key"] for row in _read_rows("text_keys.csv")}
"""Keys in text maps (UDMF) by the name of the flag, such as `ML_SECRET`."""

_TYPES = {"int": int, "float": float, "bool": bool, "str": str}

TEXT_FIELDS = {
    block: {
        row["name"]: _TYPES[row["kind"]]
        for row in _read_rows("text_fields.csv")
        if row["block"] == block
    }
    for block in ("sector", "sidedef", "linedef", "thing")
}
"""The types of the fields that text maps can have, by the kind of block."""

GZDOOM_FIELDS = frozenset(
    (row["block"], row["name"])
    for row in _read_rows("text_fields.csv")
    if row["engine"] == "gzdoom"
)
"""Block and name of the fields that ZDoom and ViZDoom do not have."""

THINGS = _read_names("thing")
"""Editor numbers by class name, or by the engine's name for map markers."""

GZDOOM_THINGS = frozenset(
    int(row["number"])
    for row in _read_rows("names.csv")
    if row["kind"] == "thing" and row["engine"] == "gzdoom"
)
"""Editor numbers that ZDoom and ViZDoom do not have."""

ENGINE_LIMITS = {
    row["name"]: EngineLimits(
        _read_ranges(row["line_types"]),
        _read_ranges(row["things"]),
        _read_ranges(row["sector_types"]),
        int(row["thing_flags"]),
    )
    for row in _read_rows("engines.csv")
}
"""Limits by the name of the engine, for those that know less than ZDoom."""

FOLDERS = {row["folder"]: row["markers"] for row in _read_rows("folders.csv")}
"""The folders of archives (`.pk3`), with how their markers in a WAD begin."""

LOCKS = {
    int(row["number"]): tuple(tuple(keys.split("|")) for keys in row["keys"].split())
    for row in _read_rows("locks.csv")
}
"""Keys by lock number: a lock opens with any one key from each of its groups."""

SKILLS = {
    int(row["number"]): Skill(
        row["name"],
        float(row["damage"]),
        float(row["ammo"]),
        row["is_fast"] == "1",
        row["is_respawning"] == "1",
    )
    for row in _read_rows("skills.csv")
}
"""Skills by number, from 1 to 5."""

TEXTURES = {
    row["name"]: Texture(int(row["width"]), int(row["height"]))
    for row in _read_rows("textures.csv")
    if row["is_flat"] == "0"
}
"""Wall textures in Freedoom 2 by name."""

FLATS = frozenset(
    row["name"] for row in _read_rows("textures.csv") if row["is_flat"] == "1"
)
"""Floor and ceiling textures in Freedoom 2, which are 64 units wide and high."""

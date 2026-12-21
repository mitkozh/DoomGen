"""What lines do and how players start it, independent of the map format."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Self

from doomgen.engine.tables import ACTIONS, ACTIVATIONS, FLAGS, LINE_TYPES
from doomgen.problems import UnknownName
from doomgen.storage import Change, InvalidValue, Role, Storable
from doomgen.storage.containers import convert_all
from doomgen.storage.reading import kind_of

ACTIVATION_MASK = FLAGS["ML_SPAC_MASK"]
_REPEAT = FLAGS["ML_REPEAT_SPECIAL"]
FOR_MONSTERS = FLAGS["ML_MONSTERSCANACTIVATE"]
TRIGGER_FLAGS = ACTIVATION_MASK | _REPEAT | FOR_MONSTERS
"""All bits that `Trigger.flags` can have."""


_NUMBER = kind_of(int)
_ID = kind_of(int | str)


class IdKind(StrEnum):
    """What a number identifies, by the prefix of its name in scripts."""

    SECTOR = "TAG"
    LINE = "LINE"
    THING = "TID"
    POLYOBJECT = "POLY"


ID_PARAMETERS: Mapping[str, IdKind] = {
    "tag": IdKind.SECTOR,
    "sectortag": IdKind.SECTOR,
    "lighttag": IdKind.SECTOR,
    "pillartag": IdKind.SECTOR,
    "controltag": IdKind.SECTOR,
    "linktag": IdKind.SECTOR,
    "id": IdKind.LINE,
    "lineid": IdKind.LINE,
    "thisid": IdKind.LINE,
    "destid": IdKind.LINE,
    "tid": IdKind.THING,
    "newtid": IdKind.THING,
    "oldtid": IdKind.THING,
    "hater": IdKind.THING,
    "hatee": IdKind.THING,
    "goal": IdKind.THING,
    "tid_of_target": IdKind.THING,
    "tid_of_emitter": IdKind.THING,
    "dest_tid": IdKind.THING,
    "source_tid": IdKind.THING,
    "group_tid": IdKind.THING,
    "other_tid": IdKind.THING,
    "po": IdKind.POLYOBJECT,
}
"""Parameters of actions that also take names."""


@dataclass(frozen=True, init=False)
class Action(Storable):
    """An action of the engine, such as `Action("Door_Raise", tag=7, speed=64)`.

    `ACTIONS` lists the names and their parameters. Arguments that are left out
    are those of the first line type in Doom with this action, or 0. Actions
    without a tag affect the area behind the line. Tags and ids can be names.
    """

    name: str
    arguments: tuple[int | str, ...]

    def __init__(self, name: str, **arguments: int | str):
        if name not in ACTIONS:
            raise UnknownName("action", name, ACTIONS)
        parameters = ACTIONS[name].parameters
        if unknown := arguments.keys() - parameters:
            raise TypeError(
                f"{name} has no argument {', '.join(sorted(unknown))}; "
                f"it takes {', '.join(parameters) or 'none'}"
            )
        given = convert_all(
            (key, _ID if key in ID_PARAMETERS else _NUMBER, value)
            for key, value in arguments.items()
        )
        defaults = zip(parameters, _DOOM_ARGUMENTS.get(name, ()), strict=False)
        values = dict.fromkeys(parameters, 0) | dict(defaults)
        values |= zip(arguments, given, strict=True)
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "arguments", tuple(values.values()))

    @property
    def number(self) -> int:
        return ACTIONS[self.name].number

    @property
    def numbers(self) -> tuple[int, ...]:
        """The arguments, once all names are replaced."""
        if names := [value for value in self.arguments if isinstance(value, str)]:
            raise ValueError(f"{self} has no number for {names[0]!r}")
        return tuple(map(int, self.arguments))

    @property
    def tag(self) -> int | str:
        """Tag of the areas that it affects, or 0 for the one behind the line."""
        position = self.tag_position
        return 0 if position is None else self.arguments[position]

    @property
    def tag_position(self) -> int | None:
        """Which of the arguments is the tag of areas, if there is one."""
        parameters = ACTIONS[self.name].parameters
        names = (name for name in ("tag", "sectortag") if name in parameters)
        return next(map(parameters.index, names), None)

    @property
    def ids(self) -> list[tuple[IdKind, int | str]]:
        """The tags and ids among its arguments."""
        parameters = ACTIONS[self.name].parameters
        return [
            (ID_PARAMETERS[key], value)
            for key, value in zip(parameters, self.arguments, strict=True)
            if key in ID_PARAMETERS and value
        ]

    def with_numbers(self, number: Callable[[IdKind, int | str], int]) -> Action:
        """The action with what `number` returns for its tags and ids."""
        options = self.options()
        name = options.pop("name")
        numbers = {
            key: number(ID_PARAMETERS[key], value)
            for key, value in options.items()
            if isinstance(value, str)
        }
        return Action(name, **{**options, **numbers})

    def with_tag(self, tag: int | str) -> Action:
        """The action for the areas with this tag."""
        if self.tag_position is None:
            raise ValueError(f"{self.name} does not affect areas")
        options = self.options()
        name = options.pop("name")
        key = ACTIONS[self.name].parameters[self.tag_position]
        return Action(name, **{**options, key: tag})

    @property
    def ends_map(self) -> bool:
        """Whether players leave the map."""
        return self.name in _EXITS

    @property
    def lock(self) -> int:
        """Number of the lock that it takes keys for, or 0."""
        lock: int = self.options().get("lock", 0)
        return lock

    def with_lock(self, lock: int) -> Action:
        """The action for a door that only opens for players with the keys."""
        options = self.options()
        name = options.pop("name")
        if name not in ("Door_Open", "Door_Raise"):
            raise ValueError(
                f"{name} cannot have a lock, only Door_Open and Door_Raise"
            )
        stays_open = {"delay": 0}
        return Action("Door_LockedRaise", **{**stays_open, **options, "lock": lock})

    def changed(self, change: Change) -> Self:
        options = {
            name: change(Role.NAME, value)
            if name in ID_PARAMETERS and isinstance(value, str)
            else value
            for name, value in self.options().items()
        }
        return self.load(options)

    def options(self) -> dict[str, Any]:
        return {
            "name": self.name,
            **dict(zip(ACTIONS[self.name].parameters, self.arguments, strict=True)),
        }

    @classmethod
    def load(cls, options: Mapping[str, Any]) -> Self:
        if "name" not in options:
            raise InvalidValue(("name", "is missing"))
        return cls(**options)

    @classmethod
    def schema(cls) -> dict[str, Any]:
        value = {"anyOf": [{"type": "integer"}, {"type": "string"}]}
        return {
            "type": "object",
            "description": inspect.cleandoc(cls.__doc__ or ""),
            "properties": {
                "type": {"const": cls.__name__},
                "name": {"enum": list(ACTIONS)},
            },
            "required": ["type", "name"],
            "additionalProperties": value,
        }

    def __str__(self) -> str:
        name, *arguments = self.options().items()
        return f"{self.name}({', '.join(f'{key}={value}' for key, value in arguments)})"


_EXITS = {"Exit_Normal", "Exit_Secret", "Teleport_NewMap", "Teleport_EndGame"}


class Activation(StrEnum):
    """What starts the action of a line, by the engine's names in `ACTIVATIONS`.

    Text maps (UDMF) can combine them and have more, such as `playeruseback`, as
    `extra` fields.
    """

    WALK = "Cross"
    ANY_WALK = "AnyCross"
    """Whoever crosses it, also projectiles."""
    USE = "Use"
    USE_THROUGH = "UseThrough"
    """Like `USE`, but lines behind it are used as well."""
    MONSTER_WALK = "MCross"
    SHOOT = "Impact"
    PUSH = "Push"
    PROJECTILE = "PCross"


@dataclass(frozen=True)
class Trigger(Storable):
    """How a line is activated; it works once unless it `repeats`."""

    activation: Activation = Activation.USE
    repeats: bool = False
    for_monsters: bool = False
    """Whether monsters can do it too."""

    @property
    def flags(self) -> int:
        """The line flags in Hexen format."""
        lowest_bit = ACTIVATION_MASK & -ACTIVATION_MASK
        return (
            ACTIVATIONS[self.activation] * lowest_bit
            | self.repeats * _REPEAT
            | self.for_monsters * FOR_MONSTERS
        )


_DOOM_ARGUMENTS = {
    line_type.action: [
        0 if argument == "tag" else int(argument) for argument in line_type.arguments
    ]
    for line_type in reversed(LINE_TYPES.values())
}

BY_HAND = Trigger(Activation.USE, repeats=True, for_monsters=True)
"""How the doors in Doom are opened."""

AT_LOAD = Trigger(Activation.WALK)
"""For actions that the engine does before the map starts, which need no player."""

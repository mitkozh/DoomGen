"""Boom's generalized line types, which combine an action from separate bits."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from functools import cache
from typing import NamedTuple

from doomgen.engine.actions import FOR_MONSTERS, Action, Activation, Trigger
from doomgen.engine.limits import TICS_PER_SECOND
from doomgen.engine.tables import (
    ARGUMENTS,
    GENERALIZED_TRIGGERS,
    GENERALIZED_TYPES,
    GENERIC_ACTIONS,
)

_DOOR_LIKE_BOOM = ARGUMENTS["DOOR_LIKE_BOOM"]
"""Added to the kind of a door that cannot be used again while it moves."""
_DOOR_BEHIND_LINE = ARGUMENTS["DOOR_BEHIND_LINE"]
"""Added to the kind of a door that then takes the tag for that of its light."""
_DOORS_THAT_WAIT = {
    GENERIC_ACTIONS[name].kind for name in ("Door_Raise", "Door_CloseWaitOpen")
}
_CHANGE = ARGUMENTS["CHANGE"]
"""How the look and the type of the area change, if they do."""
_CHANGE_LIKE_NEIGHBOR = ARGUMENTS["CHANGE_LIKE_NEIGHBOR"]
"""Added if they become those of a neighbor and not those in front of the line."""
_NOT_ADJUSTED = ARGUMENTS["FLOOR_NOT_ADJUSTED"]


class _Meaning(NamedTuple):
    """What a line type does, apart from the tag."""

    action: str
    flags: int
    arguments: tuple[int, ...]


def find_generalized(action: Action, trigger: Trigger) -> tuple[int, int] | None:
    """Number and tag of a line type for a finished action, if there is one."""
    flags = trigger.flags & ~(FOR_MONSTERS if action.lock else 0)
    for form in _generic_forms(action):
        tag, *arguments = form.numbers
        meaning = _Meaning(form.name, flags, _simplify(form.name, *arguments))
        number = _numbers().get(meaning)
        if number is not None:
            return number, tag
    return None


@cache
def _numbers() -> dict[_Meaning, int]:
    found: dict[_Meaning, int] = {}
    for numbers in GENERALIZED_TYPES:
        for number in numbers:
            found.setdefault(_read(numbers, number), number)
    return found


def _read(numbers: range, number: int) -> _Meaning:
    """What ZDoom takes from the bits of a number."""
    kind = GENERALIZED_TYPES[numbers]
    values: defaultdict[str, int] = defaultdict(int)
    for rule in kind.rules:
        values[rule.target] |= rule.values.get(number & rule.mask, 0)
    start = GENERALIZED_TRIGGERS[number % len(GENERALIZED_TRIGGERS)]
    if kind.action == "Generic_Door" and start.is_behind_line:
        values["arg3"] |= _DOOR_BEHIND_LINE
    return _Meaning(
        kind.action,
        Trigger(Activation(start.activation), start.repeats).flags | values["flags"],
        _simplify(kind.action, *(values[f"arg{index}"] for index in range(2, 6))),
    )


def _simplify(action: str, *arguments: int) -> tuple[int, ...]:
    """The arguments after the tag, without the details that change nothing."""
    first, second, third, last = arguments
    if action == "Generic_Door":
        second &= ~_DOOR_LIKE_BOOM
        if second & ~_DOOR_BEHIND_LINE not in _DOORS_THAT_WAIT:
            third = 0
    elif action in ("Generic_Floor", "Generic_Ceiling") and not last & _CHANGE:
        last &= ~_CHANGE_LIKE_NEIGHBOR
    return first, second, third, last


def _generic_forms(action: Action) -> Iterator[Action]:
    """Generic actions that do the same."""
    options = action.options()
    name = options.pop("name")
    group = name.split("_")[0]
    if group == "Generic":
        yield action
    elif group == "Door":
        yield from _door_forms(name, **options)
    elif group == "Plat" and name.endswith("Lip"):
        yield from _lift_forms(name.removesuffix("Lip"), **options)
    elif group in ("Floor", "Ceiling"):
        yield from _mover_forms(name, **options)


def _door_forms(
    name: str,
    tag: int = 0,
    speed: int = 0,
    delay: int = 0,
    lock: int = 0,
    lighttag: int = 0,
    **others: int,
) -> Iterator[Action]:
    if name == "Door_LockedRaise":
        name = "Door_Raise" if delay else "Door_Open"
    generic = GENERIC_ACTIONS.get(name)
    if generic is None or others:
        return
    if name == "Door_Raise":
        delay = _to_eighths(delay)
    details = {"speed": speed, "delay": delay, "lock": lock}
    if not tag:
        kind = generic.kind | _DOOR_BEHIND_LINE
        yield Action(generic.name, tag=lighttag, kind=kind, **details)
    if not lighttag:
        yield Action(generic.name, tag=tag, kind=generic.kind, **details)


def _lift_forms(
    name: str, tag: int = 0, speed: int = 0, delay: int = 0, **others: int
) -> Iterator[Action]:
    generic = GENERIC_ACTIONS.get(name)
    if generic and not any(others.values()):
        yield Action(
            generic.name,
            tag=tag,
            speed=speed,
            delay=_to_eighths(delay),
            target=generic.kind,
        )


def _mover_forms(
    name: str,
    tag: int = 0,
    speed: int = 0,
    height: int = 0,
    adjust: int = _NOT_ADJUSTED,
    **others: int,
) -> Iterator[Action]:
    if name.endswith("Times8"):
        name, height = name.removesuffix("Times8"), 8 * height
    generic = GENERIC_ACTIONS.get(name)
    if generic is None or adjust != _NOT_ADJUSTED or any(others.values()):
        return
    yield Action(
        generic.name,
        tag=tag,
        speed=speed,
        height=height,
        target=generic.kind,
        change_model_direct_crush=generic.direction,
    )


def _to_eighths(tics: int) -> int:
    """Eighths of a second, in which generic actions count."""
    return round(8 * tics / TICS_PER_SECOND)

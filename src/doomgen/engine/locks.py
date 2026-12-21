"""Locks of doors and the keys that open them."""

from __future__ import annotations

from collections.abc import Collection
from enum import IntEnum
from typing import Any

from doomgen.engine.tables import LOCKS
from doomgen.problems import did_you_mean

_NUMBERS = {frozenset(groups): number for number, groups in reversed(LOCKS.items())}

_RED = ("RedCard", "RedSkull")
_BLUE = ("BlueCard", "BlueSkull")
_YELLOW = ("YellowCard", "YellowSkull")


def _opened_by(*groups: tuple[str, ...]) -> int:
    """Number of the lock that needs one key from each group."""
    return _NUMBERS[frozenset(groups)]


class Lock(IntEnum):
    """Lock numbers; those of a color open with its keycard or its skull key."""

    RED = _opened_by(_RED)
    BLUE = _opened_by(_BLUE)
    YELLOW = _opened_by(_YELLOW)
    ALL_COLORS = _opened_by(_RED, _BLUE, _YELLOW)
    RED_KEYCARD = _opened_by(("RedCard",))
    BLUE_KEYCARD = _opened_by(("BlueCard",))
    YELLOW_KEYCARD = _opened_by(("YellowCard",))
    RED_SKULL_KEY = _opened_by(("RedSkull",))
    BLUE_SKULL_KEY = _opened_by(("BlueSkull",))
    YELLOW_SKULL_KEY = _opened_by(("YellowSkull",))

    @property
    def keys(self) -> tuple[str, ...]:
        """Class names of the keys of which each opens it alone, keycards first."""
        groups = LOCKS[self]
        return groups[0] if len(groups) == 1 else ()


def lock_number(lock: str | int) -> int:
    """Number for a `Lock` name or a number in `LOCKS`."""
    if lock in Lock.__members__:
        return Lock[str(lock)].value
    if isinstance(lock, int) and lock in LOCKS:
        return int(lock)
    hint = did_you_mean(str(lock), Lock.__members__)
    raise ValueError(f"unknown lock {lock!r}. {hint}".strip())


def use_name(value: Any) -> Any:
    """The name of a `Lock`, whose number could also be that of a thing."""
    return value.name if isinstance(value, Lock) else value


def lock_name(number: int) -> str:
    """Name of a `Lock`, or the number of another one."""
    try:
        return Lock(number).name
    except ValueError:
        return str(number)


def opens(keys: Collection[str], lock: int) -> bool:
    """Whether somebody with these keys, given as class names, can open a lock."""
    return all(any(key in keys for key in group) for group in LOCKS[lock])

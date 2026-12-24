"""Config files with which ViZDoom loads a map."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

BUTTONS = (
    "MOVE_FORWARD",
    "MOVE_BACKWARD",
    "MOVE_LEFT",
    "MOVE_RIGHT",
    "TURN_LEFT",
    "TURN_RIGHT",
    "USE",
    "ATTACK",
)
USER_VARIABLES = range(1, 61)
"""The global script variables that ViZDoom reads, as `USER1` and so on."""


def list_variables(numbers: Mapping[str, int]) -> list[str]:
    """What agents can read: their health and all script variables with a number."""
    found = sorted({*numbers.values()} & {*USER_VARIABLES})
    return ["HEALTH", *(f"USER{number}" for number in found)]


def write_config(settings: Mapping[str, Any]) -> str:
    """One line for each setting."""
    return "".join(f"{key} = {_literal(value)}\n" for key, value in settings.items())


def _literal(value: Any) -> str:
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (list, tuple)):
        return f"{{ {' '.join(map(str, value))} }}"
    return str(value)

"""What annotations of fields can say about their values."""

from __future__ import annotations

import enum
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any


class InvalidValue(ValueError):
    """Settings that are not possible, with the path to each of them."""

    def __init__(self, *mistakes: tuple[str, str]):
        self.mistakes = mistakes
        super().__init__(
            "\n".join(
                f"{path}: {message}" if path else message for path, message in mistakes
            )
        )

    def below(self, key: str | int) -> InvalidValue:
        """The same mistakes, seen from the object with the setting `key`."""
        prefix = f"[{key}]" if isinstance(key, int) else key
        return InvalidValue(
            *(
                (prefix + ("." if path and path[0] != "[" else "") + path, message)
                for path, message in self.mistakes
            )
        )


@dataclass(frozen=True)
class Between:
    """Limits of a number, to annotate a field with."""

    lowest: float = -math.inf
    highest: float = math.inf


def AtLeast(lowest: float) -> Between:  # noqa: N802
    return Between(lowest)


@dataclass(frozen=True)
class Matches:
    """A regular expression for text, to annotate a field with."""

    pattern: str
    name: str
    """What matching text is, for messages."""


@dataclass(frozen=True)
class Known:
    """The type of the value for every possible key, to annotate a dictionary with."""

    name: str
    """That of its definition in schemas."""
    fields: Mapping[str, type]

    def __hash__(self) -> int:
        return hash((self.name, frozenset(self.fields.items())))


class Role(enum.StrEnum):
    """What a value stands for, to annotate a field with."""

    NAME = "name"
    """That of an area, or of a tag or an id."""
    POINT = "point"
    ANGLE = "angle"
    OUTLINE = "outline"
    THING = "thing"
    """A kind of thing."""


Change = Callable[[Role, Any], Any]
"""Gives the new value for one that has a role."""

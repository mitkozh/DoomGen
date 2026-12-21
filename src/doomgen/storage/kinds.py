"""The sets of values that a setting can have."""

from __future__ import annotations

import base64
import binascii
import enum
import math
import re
from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from numbers import Integral, Real
from typing import Any

from shapely.geometry import mapping
from shapely.geometry.base import BaseGeometry

from doomgen.problems import did_you_mean
from doomgen.storage.annotations import Between, Change, InvalidValue, Matches, Role

Json = dict[str, Any]


class Kind(ABC):
    """A set of possible values, given in Python or read from JSON."""

    name: str
    """In messages, such as "a whole number"."""
    title: str = ""
    """That of the definition which all schemas share, for longer ones."""

    def convert(self, value: Any) -> Any:
        """The value as it is stored. Raises `InvalidValue`."""
        if not self.accepts(value):
            raise self.mistake(value)
        return value

    def accepts(self, value: Any) -> bool:
        return True

    def replace(self, value: Any, change: Change) -> Any:
        """The value with changes to everything in it that has a role."""
        return value

    def mistake(self, value: Any) -> InvalidValue:
        shown = repr(value)
        shown = shown if len(shown) <= 60 else f"{type(value).__name__} {shown[:50]}..."
        return InvalidValue(("", f"expected {self.name}, got {shown}"))

    def schema(self) -> Json:
        """The JSON schema, or a reference to the shared definition."""
        return refer(self.title) if self.title else self.definition()

    @abstractmethod
    def definition(self) -> Json:
        """The whole JSON schema."""

    def inner(self) -> Iterable[Kind]:
        """The kinds of what it consists of."""
        return ()

    def nested(self) -> Iterator[Kind]:
        """This kind and everything in it."""
        yield self
        for kind in self.inner():
            yield from kind.nested()


@dataclass(frozen=True)
class Number(Kind):
    is_whole: bool
    limits: Between = Between()

    @property
    def name(self) -> str:  # type: ignore[override]
        text = "a whole number" if self.is_whole else "a number"
        lowest, highest = self.limits.lowest, self.limits.highest
        if lowest > -math.inf and highest < math.inf:
            return f"{text} from {lowest} to {highest}"
        if lowest > -math.inf:
            return f"{text} of at least {lowest}"
        return f"{text} of at most {highest}" if highest < math.inf else text

    def convert(self, value: Any) -> Any:
        found = super().convert(value)
        if self.is_whole and not isinstance(found, Integral):
            return int(float(found))
        return found

    def accepts(self, value: Any) -> bool:
        return (
            _is_number(value)
            and (value == int(value) or not self.is_whole)
            and self.limits.lowest <= value <= self.limits.highest
        )

    def definition(self) -> Json:
        limits = {"minimum": self.limits.lowest, "maximum": self.limits.highest}
        return {
            "type": "integer" if self.is_whole else "number",
            **{name: limit for name, limit in limits.items() if math.isfinite(limit)},
        }


def _is_number(value: Any) -> bool:
    is_real = isinstance(value, Real) and not isinstance(value, bool)
    return is_real and math.isfinite(value)


@dataclass(frozen=True)
class Simple(Kind):
    """Text, True or False, or nothing."""

    of: type
    name: str
    json_type: str

    def accepts(self, value: Any) -> bool:
        return isinstance(value, self.of)

    def definition(self) -> Json:
        return {"type": self.json_type}


@dataclass(frozen=True)
class Pattern(Kind):
    """Text of a certain form."""

    form: Matches

    @property
    def name(self) -> str:  # type: ignore[override]
        return self.form.name

    def accepts(self, value: Any) -> bool:
        return isinstance(value, str) and bool(re.fullmatch(self.form.pattern, value))

    def definition(self) -> Json:
        return {"type": "string", "pattern": f"^{self.form.pattern}$"}


class Anything(Kind):
    name = "anything"

    def definition(self) -> Json:
        return {}


@dataclass(frozen=True)
class Choice(Kind):
    """One of a few values, or a member of an enumeration."""

    values: tuple[Any, ...]

    @property
    def name(self) -> str:  # type: ignore[override]
        return "one of " + ", ".join(str(value) for value in self.values)

    def convert(self, value: Any) -> Any:
        for choice in self.values:
            if value == choice:
                return choice
        mistake = self.mistake(value)
        hint = did_you_mean(str(value), map(str, self.values))
        raise InvalidValue(("", f"{mistake}. {hint}")) if hint else mistake

    def accepts(self, value: Any) -> bool:
        return value in self.values

    def definition(self) -> Json:
        return {"enum": [plain(value) for value in self.values]}


@dataclass(frozen=True)
class Flags(Kind):
    """A number in which every bit is a member of an enumeration."""

    of: type[enum.IntFlag]

    @property
    def name(self) -> str:  # type: ignore[override]
        return f"a combination of {self.of.__name__}"

    def convert(self, value: Any) -> Any:
        return self.of(int(super().convert(value)))

    def accepts(self, value: Any) -> bool:
        is_whole = _is_number(value) and value == int(value)
        return is_whole and not int(value) & ~sum(self.of)

    def definition(self) -> Json:
        return {"type": "integer", "minimum": 0, "maximum": sum(self.of)}


class Binary(Kind):
    name = "bytes"

    def convert(self, value: Any) -> Any:
        if isinstance(value, Mapping) and set(value) == {"base64"}:
            try:
                return base64.b64decode(value["base64"], validate=True)
            except (binascii.Error, TypeError, ValueError) as error:
                raise InvalidValue(("base64", str(error))) from error
        return super().convert(value)

    def accepts(self, value: Any) -> bool:
        return isinstance(value, bytes)

    def definition(self) -> Json:
        return object_of({"base64": {"type": "string"}})


@dataclass(frozen=True)
class Meaningful(Kind):
    """Values of another kind that have a role."""

    kind: Kind
    role: Role

    @property
    def name(self) -> str:  # type: ignore[override]
        return self.kind.name

    def convert(self, value: Any) -> Any:
        return self.kind.convert(value)

    def accepts(self, value: Any) -> bool:
        return self.kind.accepts(value)

    def replace(self, value: Any, change: Change) -> Any:
        return change(self.role, value)

    def definition(self) -> Json:
        return self.kind.schema()

    def inner(self) -> Iterable[Kind]:
        return (self.kind,)


@dataclass(frozen=True)
class Either(Kind):
    kinds: tuple[Kind, ...]

    @property
    def name(self) -> str:  # type: ignore[override]
        return " or ".join(kind.name for kind in self.kinds)

    def convert(self, value: Any) -> Any:
        mistakes: list[InvalidValue] = []
        for kind in self.kinds:
            try:
                return kind.convert(value)
            except InvalidValue as error:
                mistakes.append(error)
        inside = [
            error for error in mistakes if any(path for path, _ in error.mistakes)
        ]
        raise inside[0] if len(inside) == 1 else self.mistake(value)

    def replace(self, value: Any, change: Change) -> Any:
        kind = next(kind for kind in self.kinds if kind.accepts(value))
        return kind.replace(value, change)

    def definition(self) -> Json:
        return {"anyOf": [kind.schema() for kind in self.kinds]}

    def inner(self) -> Iterable[Kind]:
        return self.kinds


def refer(title: str) -> Json:
    return {"$ref": f"#/$defs/{title}"}


def object_of(properties: Json, optional: Iterable[str] = ()) -> Json:
    """The schema of an object with nothing but these properties."""
    return {
        "type": "object",
        "properties": properties,
        "required": [name for name in properties if name not in optional],
        "additionalProperties": False,
    }


def list_of(items: Json) -> Json:
    return {"type": "array", "items": items}


def plain(value: Any) -> Any:
    """What JSON stores for a value without settings of its own."""
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, bytes):
        return {"base64": base64.b64encode(value).decode("ascii")}
    if isinstance(value, BaseGeometry):
        return mapping(value)
    if isinstance(value, bool):
        return value
    if isinstance(value, Integral):
        return int(value)
    return float(value) if isinstance(value, Real) else value

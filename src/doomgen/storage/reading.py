"""Finding the kind of values that an annotation describes."""

from __future__ import annotations

import enum
import types
import typing
from collections.abc import Mapping
from dataclasses import dataclass, replace
from functools import cache
from typing import TYPE_CHECKING, Annotated, Any, Literal

import shapely

from doomgen.problems import did_you_mean
from doomgen.storage.annotations import (
    Between,
    Change,
    InvalidValue,
    Known,
    Matches,
    Role,
)
from doomgen.storage.containers import Few, FrozenMapping, Many, Table, convert_all
from doomgen.storage.kinds import (
    Anything,
    Binary,
    Choice,
    Either,
    Flags,
    Json,
    Kind,
    Meaningful,
    Number,
    Pattern,
    Simple,
    object_of,
    refer,
)
from doomgen.storage.outlines import Outline

if TYPE_CHECKING:
    from doomgen.storage.storable import Storable


@dataclass(frozen=True)
class Record(Kind):
    """A dictionary of which all possible keys are known."""

    items: Known

    name = "a dictionary"

    @property
    def title(self) -> str:  # type: ignore[override]
        return self.items.name

    def convert(self, value: Any) -> Any:
        given = super().convert(value)
        unknown = [
            (str(key), f"unknown setting. {did_you_mean(str(key), self.items.fields)}")
            for key in given
            if key not in self.items.fields
        ]
        if unknown:
            raise InvalidValue(*((key, text.strip()) for key, text in unknown))
        found = convert_all(
            (key, kind_of(self.items.fields[key]), item) for key, item in given.items()
        )
        return FrozenMapping(dict(zip(given, found, strict=True)))

    def accepts(self, value: Any) -> bool:
        return isinstance(value, Mapping)

    def definition(self) -> Json:
        kinds = {key: kind_of(item) for key, item in self.items.fields.items()}
        properties = {key: kind.schema() for key, kind in kinds.items()}
        return object_of(properties, optional=properties)


@dataclass(frozen=True)
class Instance(Kind):
    """An object of a class or of one of its subclasses."""

    base: type[Storable]

    @property
    def name(self) -> str:  # type: ignore[override]
        name = self.base.__name__
        return f"{'an' if name[0] in 'AEIOU' else 'a'} {name}"

    @property
    def title(self) -> str:  # type: ignore[override]
        choices, name = self.base.choices(), self.base.__name__
        if choices == [self.base]:
            return ""
        return f"Any{name}" if self.base in choices else name

    def convert(self, value: Any) -> Any:
        if not isinstance(value, Mapping):
            return super().convert(value)
        options = dict(value)
        found = self._find_type(options.pop("type", None))
        if not issubclass(found, self.base):
            raise InvalidValue(
                ("", f"expected {self.name}, got {Instance(found).name}")
            )
        try:
            return found.load(options)
        except InvalidValue:
            raise
        except (TypeError, ValueError) as error:
            raise InvalidValue(("", str(error))) from error

    def accepts(self, value: Any) -> bool:
        return isinstance(value, self.base)

    def replace(self, value: Any, change: Change) -> Any:
        return value.changed(change)

    def schema(self) -> Json:
        return refer(self.title or self.base.__name__)

    def definition(self) -> Json:
        return {"anyOf": [refer(found.__name__) for found in self.base.choices()]}

    def _find_type(self, name: object) -> type[Storable]:
        """The class with this name, which may be left out if there is only one."""
        choices = {found.__name__: found for found in self.base.choices()}
        if name is None and len(choices) == 1:
            return next(iter(choices.values()))
        found = self.base.types.get(str(name))
        if found is None or found not in found.choices():
            hint = did_you_mean(str(name), choices)
            message = f"unknown type {name!r}. {hint}" if name else "has no type"
            raise InvalidValue(("", message.strip()))
        return found


_SIMPLE: dict[Any, Kind] = {
    int: Number(is_whole=True),
    float: Number(is_whole=False),
    str: Simple(str, "text", "string"),
    bool: Simple(bool, "True or False", "boolean"),
    types.NoneType: Simple(types.NoneType, "None", "null"),
    bytes: Binary(),
    **dict.fromkeys((shapely.Polygon, shapely.MultiPolygon), Outline()),
}


@cache
def kind_of(annotation: Any) -> Kind:
    """The kind of values that an annotation describes."""
    if annotation in _SIMPLE:
        return _SIMPLE[annotation]
    if isinstance(annotation, type) and issubclass(annotation, enum.IntFlag):
        return Flags(annotation)
    if isinstance(annotation, type) and issubclass(annotation, enum.Enum):
        return Choice(tuple(annotation))
    if hasattr(annotation, "choices") and isinstance(annotation, type):
        return Instance(annotation)
    return _kind_of_generic(typing.get_origin(annotation), typing.get_args(annotation))


def _kind_of_generic(origin: Any, arguments: tuple[Any, ...]) -> Kind:
    if origin is Annotated:
        return _limit(kind_of(arguments[0]), arguments[1:])
    if origin is Literal:
        return Choice(arguments)
    if origin in (typing.Union, types.UnionType):
        if float in arguments:  # which has whole numbers too, and keeps them
            arguments = tuple(kind for kind in arguments if kind is not int)
        kinds = tuple(dict.fromkeys(map(kind_of, arguments)))
        return kinds[0] if len(kinds) == 1 else Either(kinds)
    if origin is tuple and arguments[-1:] == (...,):
        return Many(kind_of(arguments[0]))
    if origin is tuple:
        return Few(tuple(map(kind_of, arguments)))
    if origin is Mapping:
        return Table(*map(kind_of, arguments))
    return Anything()


def _limit(kind: Kind, details: tuple[Any, ...]) -> Kind:
    for detail in sorted(details, key=lambda detail: isinstance(detail, Role)):
        if isinstance(detail, Between) and isinstance(kind, Number):
            kind = replace(kind, limits=detail)
        elif isinstance(detail, Matches):
            kind = Pattern(detail)
        elif isinstance(detail, Known):
            kind = Record(detail)
        elif isinstance(detail, Role):
            kind = Meaningful(kind, detail)
    return kind

"""Objects whose settings are checked and can be saved."""

from __future__ import annotations

import inspect
import typing
from abc import ABC
from collections.abc import Mapping
from dataclasses import MISSING, Field, fields
from functools import cache
from typing import Any, ClassVar, Self

from doomgen.problems import did_you_mean
from doomgen.storage.annotations import Change, InvalidValue
from doomgen.storage.containers import convert_all
from doomgen.storage.kinds import Json, Kind
from doomgen.storage.reading import kind_of


class Storable(ABC):  # noqa: B024
    """Base for frozen dataclasses, whose annotations say what they accept.

    Subclasses register themselves under their name. Those that are only there to
    be subclassed say so with `is_base=True`.
    """

    types: ClassVar[dict[str, type[Storable]]] = {}
    is_base: ClassVar[bool] = True

    def __init_subclass__(cls, is_base: bool = False, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        cls.is_base = is_base
        if "type" in cls.__dict__.get("__annotations__", {}):
            raise TypeError(f"{cls.__name__}.type would hide the name of the class")
        known = Storable.types.get(cls.__name__, cls)
        if known.__module__ != cls.__module__:
            raise TypeError(f"{known.__module__} already defines {cls.__name__}")
        Storable.types[cls.__name__] = cls

    def __post_init__(self) -> None:
        """Raises `InvalidValue` for settings that are not possible."""
        kinds = field_kinds(type(self))
        found = convert_all(
            (name, kind, getattr(self, name)) for name, kind in kinds.items()
        )
        for name, value in zip(kinds, found, strict=True):
            object.__setattr__(self, name, value)

    @classmethod
    def choices(cls) -> list[type[Self]]:
        """The class and its subclasses, without abstract ones."""
        return [
            found
            for found in Storable.types.values()
            if issubclass(found, cls)
            and not (found.is_base or inspect.isabstract(found))
        ]

    def options(self) -> dict[str, Any]:
        """Settings that create the same object, without those at their default."""
        return {
            field.name: value
            for field in _settings(type(self))
            if (value := getattr(self, field.name)) != _default(field)
        }

    def changed(self, change: Change) -> Self:
        """A copy with changes to all settings that have a role."""
        settings = {
            name: kind.replace(getattr(self, name), change)
            for name, kind in field_kinds(type(self)).items()
        }
        return type(self)(**settings)

    @classmethod
    def load(cls, options: Mapping[str, Any]) -> Self:
        """Create an object from JSON. Raises `InvalidValue` with all mistakes."""
        kinds = field_kinds(cls)
        mistakes = [
            (name, f"unknown setting. {did_you_mean(name, kinds)}".strip())
            for name in options
            if name not in kinds
        ] + [(name, "is missing") for name in _needed(cls) if name not in options]
        given = {name: kind for name, kind in kinds.items() if name in options}
        try:
            found = convert_all(
                (name, kind, options[name]) for name, kind in given.items()
            )
        except InvalidValue as error:
            mistakes += error.mistakes
        if mistakes:
            raise InvalidValue(*mistakes)
        return cls(**dict(zip(given, found, strict=True)))

    @classmethod
    def schema(cls) -> Json:
        """The JSON schema for `options`."""
        properties = {name: kind.schema() for name, kind in field_kinds(cls).items()}
        return {
            "type": "object",
            "description": inspect.cleandoc(cls.__doc__ or ""),
            "properties": {"type": {"const": cls.__name__}, **properties},
            "required": ["type", *_needed(cls)],
            "additionalProperties": False,
        }


@cache
def field_kinds(cls: type[Storable]) -> dict[str, Kind]:
    """The kind of every setting."""
    hints = typing.get_type_hints(cls, include_extras=True)
    return {field.name: kind_of(hints[field.name]) for field in _settings(cls)}


def _settings(cls: type[Storable]) -> tuple[Field[Any], ...]:
    return tuple(field for field in fields(cls) if field.init)  # type: ignore[arg-type]


def _needed(cls: type[Storable]) -> list[str]:
    return [field.name for field in _settings(cls) if _default(field) is MISSING]


def _default(field: Field[Any]) -> Any:
    if field.default_factory is not MISSING:
        return field.default_factory()
    return field.default

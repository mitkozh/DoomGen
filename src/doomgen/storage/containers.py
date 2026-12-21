"""Lists and dictionaries as settings."""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any, TypeVar

from doomgen.storage.annotations import Change, InvalidValue
from doomgen.storage.kinds import Json, Kind, list_of

K = TypeVar("K", bound=Hashable)


V = TypeVar("V", bound=Hashable)


class FrozenMapping(Mapping[K, V]):
    """A read-only copy of a dictionary."""

    def __init__(self, items: Mapping[K, V]):
        self._items = dict(items)

    def __getitem__(self, key: K) -> V:
        return self._items[key]

    def __iter__(self) -> Iterator[K]:
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)

    def __hash__(self) -> int:
        return hash(frozenset(self._items.items()))

    def __repr__(self) -> str:
        return repr(self._items)


@dataclass(frozen=True)
class Many(Kind):
    """Any number of values of one kind."""

    item: Kind

    @property
    def name(self) -> str:  # type: ignore[override]
        return "a list"

    def convert(self, value: Any) -> Any:
        return tuple(
            convert_all(
                (index, self.item, item)
                for index, item in enumerate(super().convert(value))
            )
        )

    def accepts(self, value: Any) -> bool:
        return isinstance(value, (list, tuple))

    def replace(self, value: Any, change: Change) -> Any:
        return tuple(self.item.replace(item, change) for item in value)

    def definition(self) -> Json:
        return list_of(self.item.schema())

    def inner(self) -> Iterable[Kind]:
        return (self.item,)


@dataclass(frozen=True)
class Few(Kind):
    """A fixed number of values, each with its own kind."""

    items: tuple[Kind, ...]

    @property
    def name(self) -> str:  # type: ignore[override]
        return f"a list of {len(self.items)}"

    def convert(self, value: Any) -> Any:
        pairs = zip(self.items, super().convert(value), strict=True)
        return tuple(convert_all((index, *pair) for index, pair in enumerate(pairs)))

    def accepts(self, value: Any) -> bool:
        return isinstance(value, (list, tuple)) and len(value) == len(self.items)

    def replace(self, value: Any, change: Change) -> Any:
        pairs = zip(self.items, value, strict=True)
        return tuple(kind.replace(item, change) for kind, item in pairs)

    def definition(self) -> Json:
        count = len(self.items)
        choices: list[Json] = []
        for item in self.items:
            if item.schema() not in choices:
                choices.append(item.schema())
        items = choices[0] if len(choices) == 1 else {"anyOf": choices}
        return list_of(items) | {"minItems": count, "maxItems": count}

    def inner(self) -> Iterable[Kind]:
        return self.items


@dataclass(frozen=True)
class Table(Kind):
    """Values of one kind by name."""

    key: Kind
    item: Kind

    name = "a dictionary"

    def convert(self, value: Any) -> Any:
        items = super().convert(value).items()
        keys = convert_all((key, self.key, key) for key in value)
        found = convert_all((key, self.item, item) for key, item in items)
        return FrozenMapping(dict(zip(keys, found, strict=True)))

    def accepts(self, value: Any) -> bool:
        return isinstance(value, Mapping) and all(isinstance(key, str) for key in value)

    def replace(self, value: Any, change: Change) -> Any:
        return {
            self.key.replace(key, change): self.item.replace(item, change)
            for key, item in value.items()
        }

    def inner(self) -> Iterable[Kind]:
        return self.key, self.item

    def definition(self) -> Json:
        return {
            "type": "object",
            "propertyNames": self.key.schema(),
            "additionalProperties": self.item.schema(),
        }


def convert_all(values: Iterable[tuple[str | int, Kind, Any]]) -> list[Any]:
    """Convert values with the key of each, and report all mistakes at once."""
    found: list[Any] = []
    mistakes: list[tuple[str, str]] = []
    for key, kind, value in values:
        try:
            found.append(kind.convert(value))
        except InvalidValue as error:
            mistakes += error.below(key).mistakes
    if mistakes:
        raise InvalidValue(*mistakes)
    return found

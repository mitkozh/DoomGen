"""Saving objects as JSON and reading them again."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from doomgen.storage.annotations import InvalidValue
from doomgen.storage.kinds import plain
from doomgen.storage.reading import kind_of
from doomgen.storage.storable import Storable

FORMAT_VERSION = 1


def to_json(value: Storable) -> str:
    return json.dumps({"version": FORMAT_VERSION, **dump(value)}, indent=2)


def from_json(text: str, cls: type[Storable] = Storable) -> Any:
    """Raises `InvalidValue`, which lists every mistake with its place."""
    try:
        content = json.loads(text)
    except json.JSONDecodeError as error:
        raise InvalidValue(("", f"is not JSON: {error}")) from error
    if not isinstance(content, dict):
        raise InvalidValue(("", f"expected an object, got {type(content).__name__}"))
    version = content.pop("version", FORMAT_VERSION)
    if version != FORMAT_VERSION:
        message = f"expected {FORMAT_VERSION}, got {version!r}"
        raise InvalidValue(("version", message))
    return kind_of(cls).convert(content)


def dump(value: Any) -> Any:
    """What JSON stores for a value."""
    if hasattr(value, "options"):
        return {
            "type": type(value).__name__,
            **{key: dump(option) for key, option in value.options().items()},
        }
    if isinstance(value, Mapping):
        return {key: dump(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [dump(item) for item in value]
    return plain(value)

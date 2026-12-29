"""JSON schemas of everything that can be saved."""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterator
from itertools import chain

from doomgen.storage.kinds import Json, Kind
from doomgen.storage.reading import Instance, Record
from doomgen.storage.saving import FORMAT_VERSION
from doomgen.storage.storable import Storable, field_kinds


def json_schema(cls: type[Storable], without: Collection[type[Storable]] = ()) -> Json:
    """A schema of what `from_json` reads for a class.

    It is complete unless it is `without` some classes. Then, it also has no settings
    that only name fields of the engine.
    """
    content = cls.schema()
    content["properties"]["version"] = {"const": FORMAT_VERSION}
    definitions = _definitions(cls)
    if without:
        records = {kind.title for kind in _kinds_in(cls) if isinstance(kind, Record)}
        removed = records | {found.__name__ for found in without}
        definitions = _reduce(content, definitions, removed)
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        **content,
        "$defs": definitions,
    }


def _reduce(content: Json, definitions: Json, removed: set[str]) -> Json:
    """Filter the schema in place and keep only the definitions it reaches."""
    kept: Json = {}

    def keep(schema: Json) -> bool:
        if "$ref" not in schema:
            return _filter(schema, keep)
        name = schema["$ref"].removeprefix("#/$defs/")
        if name in removed:
            return False
        if name not in kept:
            kept[name] = definitions[name]
            if not keep(kept[name]):
                del kept[name]
                removed.add(name)
                return False
        return True

    keep(content)
    return kept


def _filter(schema: Json, keep: Callable[[Json], bool]) -> bool:
    """Remove unavailable settings and choices, allowing empty containers."""
    if "anyOf" in schema:
        schema["anyOf"] = [choice for choice in schema["anyOf"] if keep(choice)]
        return bool(schema["anyOf"])
    if "properties" in schema:
        required = schema.get("required", [])
        kept = {
            name: kind
            for name, kind in schema["properties"].items()
            if keep(kind)
            and (name in required or kind.get("anyOf") != [{"type": "null"}])
        }
        schema["properties"] = kept
        schema["required"] = [name for name in required if name in kept]
    for key in ("items", "propertyNames", "additionalProperties"):
        child = schema.get(key)
        if isinstance(child, dict) and not keep(child):
            schema[key] = False
    return True


def _definitions(cls: type[Storable]) -> dict[str, Json]:
    """The schemas of everything that objects of a class can contain."""
    found: dict[str, Json] = {}
    classes: dict[str, Json] = {}
    for kind in _kinds_in(cls):
        if kind.title and kind.title not in found:
            found[kind.title] = kind.definition()
        if isinstance(kind, Instance):
            classes |= {one.__name__: one.schema() for one in kind.base.choices()}
    return found | classes


def _kinds_in(cls: type[Storable]) -> Iterator[Kind]:
    """The kinds of all settings of a class, and of the classes in them."""
    classes = [cls]
    for one in classes:
        for kind in chain.from_iterable(k.nested() for k in field_kinds(one).values()):
            yield kind
            if isinstance(kind, Instance):
                classes += [new for new in kind.base.choices() if new not in classes]

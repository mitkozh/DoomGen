"""JSON schemas of everything that can be saved."""

from __future__ import annotations

import json
import re
from collections.abc import Collection, Iterator
from itertools import chain

from doomgen.storage.kinds import Json, Kind, refer
from doomgen.storage.reading import Instance, Record
from doomgen.storage.saving import FORMAT_VERSION
from doomgen.storage.storable import Storable, field_kinds

_LINK = re.compile(r'"#/\$defs/(\w+)"')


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
        unused = {
            kind.title
            for kind in _kinds_in(cls)
            if isinstance(kind, Instance) and {*kind.base.choices()} <= {*without}
        }
        removed = records | unused | {found.__name__ for found in without}
        links = [refer(name) for name in removed]
        content = _without(content, links)
        definitions = _reduce(content, definitions, links)
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        **content,
        "$defs": definitions,
    }


def _reduce(content: Json, definitions: Json, links: Collection[Json]) -> Json:
    """The definitions that some content needs, without these links."""
    kept: Json = {}
    waiting = [content]
    while waiting:
        for name in _LINK.findall(json.dumps(waiting.pop())):
            if name not in kept:
                kept[name] = _without(definitions[name], links)
                waiting.append(kept[name])
    return kept


def _without(schema: Json, links: Collection[Json]) -> Json:
    """The schema without all choices and settings that point to one of the links."""
    if "anyOf" in schema:
        choices = [choice for choice in schema["anyOf"] if choice not in links]
        return {**schema, "anyOf": choices}
    settings = schema.get("properties", {}).items()
    links = [*links, *({"anyOf": [link, {"type": "null"}]} for link in links)]
    kept = {name: kind for name, kind in settings if kind not in links}
    return {**schema, "properties": kept} if settings else schema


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

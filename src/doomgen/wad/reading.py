"""Reading maps that already exist."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from doomgen.defaults import LIGHT_LEVEL
from doomgen.engine.actions import ACTIVATION_MASK
from doomgen.engine.sectors import from_zdoom
from doomgen.engine.things import ALL_MODES
from doomgen.wad.file import InvalidWad, WadFile
from doomgen.wad.formats import DOOM, HEXEN, UDMF, MapFormat
from doomgen.wad.formats.base import MAX_ARGUMENTS
from doomgen.wad.formats.binary import NO_SCRIPTS
from doomgen.wad.formats.text import (
    ACTIVATION_KEYS,
    ENCODING,
    LINE_FLAG_KEYS,
    LINEDEF_KEYS,
    NAMESPACE,
    SECTOR_KEYS,
    SIDEDEF_KEYS,
    TEXT,
    THING_FLAG_KEYS,
    THING_KEYS,
    VERTEX_KEYS,
    Key,
)
from doomgen.wad.mapdata import DoomMapData, Linedef, Sector, Sidedef, Thing, Vertex
from doomgen.wad.records import (
    DOOM_LINEDEF,
    DOOM_THING,
    HEXEN_LINEDEF,
    HEXEN_THING,
    NO_SIDEDEF,
    SECTOR,
    SIDEDEF,
    VERTEX,
    Record,
)
from doomgen.wad.textmap import read_blocks

Entry = dict[str, Any]

_MODE_KEYS = [
    name for bit, names in THING_FLAG_KEYS.items() if bit & ALL_MODES for name in names
]
UNSIGNED = 2**16
_ARGUMENTS = [f"arg{index}" for index in range(MAX_ARGUMENTS)]


def read_map(path: str | Path, name: str | None = None) -> DoomMapData:
    """A map of a WAD, by default the first one, to change and save it.

    Raises `InvalidWad` if it is not there or cannot be stored as `DoomMapData`.
    """
    maps = WadFile.read(path).maps
    if not maps:
        raise InvalidWad(f"{path} has no maps")
    name = name or next(iter(maps))
    if name not in maps:
        raise InvalidWad(f"{path} has no map {name}, only {', '.join(maps)}")
    lumps = maps[name]
    reader = _find_reader(name, lumps)
    data = DoomMapData(name, reader.format)
    vertices = [Vertex(**entry) for entry in reader.vertices()]
    data.sectors = [Sector(**entry) for entry in reader.sectors()]
    data.sidedefs = [Sidedef(**entry) for entry in reader.sidedefs()]
    data.linedefs = [Linedef(**entry) for entry in reader.linedefs()]
    # Node builders add vertices to the end that no line uses.
    used = [
        end for line in data.linedefs for end in (line.start_vertex, line.end_vertex)
    ]
    data.set_vertices(vertices[: max(used, default=-1) + 1])
    data.things = [Thing(**entry) for entry in reader.things()]
    data.dialogue = lumps.get("DIALOGUE")
    behavior = lumps.get("BEHAVIOR")
    if behavior and behavior != NO_SCRIPTS:
        data.behavior = behavior
        if source := lumps.get("SCRIPTS"):
            data.scripts = source.rstrip(b"\0").decode("utf-8", "replace")
    return data


class _Reader(ABC):
    """Finds the fields that map data has for every part of a map."""

    format: MapFormat

    @abstractmethod
    def vertices(self) -> Iterator[Entry]: ...

    @abstractmethod
    def sectors(self) -> Iterator[Entry]: ...

    @abstractmethod
    def sidedefs(self) -> Iterator[Entry]: ...

    @abstractmethod
    def linedefs(self) -> Iterator[Entry]: ...

    @abstractmethod
    def things(self) -> Iterator[Entry]: ...


class _DoomReader(_Reader):
    format: MapFormat = DOOM
    line_record: Record = DOOM_LINEDEF
    thing_record: Record = DOOM_THING

    def __init__(self, lumps: Mapping[str, bytes]):
        self._lumps = lumps

    def vertices(self) -> Iterator[Entry]:
        return self._records("VERTEXES", VERTEX)

    def sectors(self) -> Iterator[Entry]:
        return self._records("SECTORS", SECTOR)

    def sidedefs(self) -> Iterator[Entry]:
        return self._records("SIDEDEFS", SIDEDEF)

    def linedefs(self) -> Iterator[Entry]:
        for entry in self._records("LINEDEFS", self.line_record):
            for side in ("front_sidedef", "back_sidedef"):
                if entry[side] == NO_SIDEDEF:
                    entry[side] = -1
            yield {"tag": 0} | _with_arguments(entry)

    def things(self) -> Iterator[Entry]:
        for entry in self._records("THINGS", self.thing_record):
            thing = {"tid": 0, "height": 0, "special": 0} | _with_arguments(entry)
            thing["flags"] = self.read_flags(thing["flags"])
            thing["angle"] = _with_sign(thing["angle"])
            if thing["flags"] & ALL_MODES:  # Others never appear.
                yield thing

    def read_flags(self, stored: int) -> int:
        """The `ThingFlags` for what the format stores."""
        return DOOM.read_thing_flags(stored)

    def _records(self, lump: str, record: Record) -> Iterator[Entry]:
        return record.unpack(self._lumps.get(lump, b""))


class _HexenReader(_DoomReader):
    format = HEXEN
    line_record = HEXEN_LINEDEF
    thing_record = HEXEN_THING

    def sectors(self) -> Iterator[Entry]:
        return map(_with_doom_special, super().sectors())

    def read_flags(self, stored: int) -> int:
        return stored


class _TextReader(_Reader):
    format = UDMF

    def __init__(self, name: str, source: bytes):
        self._name = name
        try:
            settings, self._blocks = read_blocks(source.decode(ENCODING))
        except ValueError as error:
            raise InvalidWad(f"{name} is not a valid text map: {error}") from error
        namespace = str(settings.get("namespace"))
        if namespace.lower() != NAMESPACE.lower():
            raise InvalidWad(f"{name} is for {namespace}, not for {NAMESPACE}")

    def vertices(self) -> Iterator[Entry]:
        return self._entries("vertex", VERTEX_KEYS)

    def sectors(self) -> Iterator[Entry]:
        return map(_with_doom_special, self._entries("sector", SECTOR_KEYS))

    def sidedefs(self) -> Iterator[Entry]:
        return self._entries("sidedef", SIDEDEF_KEYS)

    def linedefs(self) -> Iterator[Entry]:
        for entry in self._entries("linedef", LINEDEF_KEYS):
            flags = _take_flags(entry["extra"], LINE_FLAG_KEYS)
            if entry["special"]:
                flags |= _take_trigger(entry["extra"])
            yield _with_arguments(entry) | {"flags": flags}

    def things(self) -> Iterator[Entry]:
        for entry in self._entries("thing", THING_KEYS):
            flags = _take_flags(entry["extra"], THING_FLAG_KEYS)
            if not flags & ALL_MODES:
                entry["extra"] |= dict.fromkeys(_MODE_KEYS, False)
            yield _with_arguments(entry) | {"flags": flags}

    def _entries(self, kind: str, keys: Mapping[str, Key]) -> Iterator[Entry]:
        for number, block in enumerate(self._blocks.get(kind, ())):
            yield _entry(dict(block), keys, f"{self._name} {kind} {number}")


def _find_reader(name: str, lumps: Mapping[str, bytes]) -> _Reader:
    if "TEXTMAP" in lumps:
        return _TextReader(name, lumps["TEXTMAP"])
    return _HexenReader(lumps) if "BEHAVIOR" in lumps else _DoomReader(lumps)


def _with_arguments(entry: Entry) -> Entry:
    """The entry with its arguments in one place, if there are any."""
    args = tuple(entry.pop(name, 0) for name in _ARGUMENTS)
    return entry | {"args": args if any(args) else ()}


def _with_doom_special(sector: Entry) -> Entry:
    """The sector with Doom's number for its type; ZDoom's own ones are `extra`."""
    number = from_zdoom(sector["special"])
    if number is None:
        extra = {**sector.get("extra", {}), "special": sector["special"]}
        return sector | {"special": 0, "extra": extra}
    return sector | {"special": number}


def _entry(values: Entry, keys: Mapping[str, Key], label: str) -> Entry:
    """The fields of a block; whatever map data has no place for is `extra`."""
    found: Entry = {}
    for name, key in keys.items():
        default = "-" if key.kind == TEXT else 0
        if name == "light_level":
            default = LIGHT_LEVEL
        value = values.pop(key.name, default if key.default is None else key.default)
        if key.kind == TEXT:
            found[name] = str(value)
        elif isinstance(value, (int, float)) and value == int(value):
            found[name] = int(value)
        elif isinstance(value, float) and key.has_decimals:
            found[name] = value
        else:
            raise InvalidWad(f"{label} has {key.name} {value}, not a whole number")
    extra = {name: value for name, value in values.items() if value is not False}
    return found | {"extra": extra}


def _with_sign(angle: int) -> int:
    """The angle that another editor stored, which may have been negative."""
    return (angle - UNSIGNED) % 360 if angle >= UNSIGNED // 2 else angle


def _take_flags(values: Entry, keys: Mapping[int, tuple[str, ...]]) -> int:
    """Turn keys into the bits that they stand for; single ones of several stay."""
    flags = 0
    for bit, names in keys.items():
        if all(name in values for name in names):
            flags |= bit
            for name in names:
                del values[name]
    return flags


def _take_trigger(values: Entry) -> int:
    """Turn the keys of what starts an action into bits.

    Map data has one trigger for each line, so keys of further ones stay.
    """
    lowest_bit = ACTIVATION_MASK & -ACTIVATION_MASK
    possible = [
        number
        for number, names in ACTIVATION_KEYS.items()
        if all(name in values for name in names)
    ]
    if not possible:
        values |= dict.fromkeys(ACTIVATION_KEYS[0], False)
        return 0
    number = max(possible, key=lambda number: len(ACTIVATION_KEYS[number]))
    for name in ACTIVATION_KEYS[number]:
        del values[name]
    return number * lowest_bit

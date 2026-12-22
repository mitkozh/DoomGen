"""The Universal Doom Map Format, which stores a map as text."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np

from doomgen.engine import ACTIVATIONS, FLAGS, TEXT_FIELDS, TEXT_KEYS
from doomgen.engine.actions import ACTIVATION_MASK
from doomgen.wad.formats.base import (
    MAX_ARGUMENTS,
    ActionFormat,
    field_values,
)
from doomgen.wad.records import check_number

if TYPE_CHECKING:
    from doomgen.wad.mapdata import DoomMapData, Linedef, Thing

NAMESPACE = "ZDoom"
ENCODING = "latin-1"
ESCAPES = str.maketrans({"\\": r"\\", '"': r"\"", "\n": r"\n", "\r": r"\r"})
"""How quoted text stores what it cannot contain."""

TEXT = "text"


@dataclass(frozen=True)
class Key:
    """Where a field is stored, as text or as a number that fits the type with a `struct` code.

    It is left out if it has the `default`.
    """

    name: str
    kind: str = "h"
    default: int | str | None = None
    has_decimals: bool = False


_ARGUMENTS = {
    f"arg{index}": Key(f"arg{index}", "i", 0) for index in range(MAX_ARGUMENTS)
}
_POSITION = {name: Key(name, has_decimals=True) for name in ("x", "y")}
VERTEX_KEYS = _POSITION
SECTOR_KEYS = {
    "floor_height": Key("heightfloor"),
    "ceiling_height": Key("heightceiling"),
    "floor_texture": Key("texturefloor", TEXT),
    "ceiling_texture": Key("textureceiling", TEXT),
    "light_level": Key("lightlevel"),
    "special": Key("special", default=0),
    "tag": Key("id", "i", 0),
}
SIDEDEF_KEYS = {
    "sector": Key("sector", "i"),
    "upper_texture": Key("texturetop", TEXT, "-"),
    "middle_texture": Key("texturemiddle", TEXT, "-"),
    "lower_texture": Key("texturebottom", TEXT, "-"),
    "x_offset": Key("offsetx", default=0),
    "y_offset": Key("offsety", default=0),
}
LINEDEF_KEYS = {
    "start_vertex": Key("v1", "i"),
    "end_vertex": Key("v2", "i"),
    "front_sidedef": Key("sidefront", "i"),
    "back_sidedef": Key("sideback", "i", -1),
    "special": Key("special", "i", 0),
    "tag": Key("id", "i", 0),
    **_ARGUMENTS,
}
THING_KEYS = {
    **_POSITION,
    "type": Key("type"),
    "angle": Key("angle", default=0),
    "height": Key("height", default=0, has_decimals=True),
    "tid": Key("id", "i", 0),
    "special": Key("special", "i", 0),
    **_ARGUMENTS,
}


_OWN_FIELDS = {
    key.name
    for keys in (SECTOR_KEYS, SIDEDEF_KEYS, LINEDEF_KEYS, THING_KEYS)
    for key in keys.values()
}
EXTRA_FIELDS = {
    block: {name: kind for name, kind in found.items() if name not in _OWN_FIELDS}
    for block, found in TEXT_FIELDS.items()
}
"""The fields that map data has no other place for than `extra`."""
EXTRA_FIELDS["sector"]["special"] = int  # For the types that only ZDoom has

LINE_FLAG_KEYS = {
    FLAGS[name]: (key,) for name, key in TEXT_KEYS.items() if name.startswith("ML_")
}
BLOCKS_PLAYERS = frozenset(
    TEXT_KEYS[name]
    for name in ("ML_BLOCKING", "ML_BLOCK_PLAYERS", "ML_BLOCKEVERYTHING", "ML_RAILING")
)
"""Keys of the lines that players cannot cross without a jump."""
BLOCKS_SIGHT = TEXT_KEYS["ML_BLOCKSIGHT"]

THING_FLAG_KEYS = {
    FLAGS["MTF_EASY"]: ("skill1", "skill2"),
    FLAGS["MTF_MEDIUM"]: ("skill3",),
    FLAGS["MTF_HARD"]: ("skill4", "skill5"),
    FLAGS["MTF_FIGHTER"]: ("class1",),
    FLAGS["MTF_CLERIC"]: ("class2",),
    FLAGS["MTF_MAGE"]: ("class3",),
    **{
        FLAGS[name]: (key,)
        for name, key in TEXT_KEYS.items()
        if name.startswith("MTF_")
    },
}
ACTIVATION_KEYS = {
    ACTIVATIONS["UseThrough"]: ("playeruse", "passuse"),
    **{
        number: (TEXT_KEYS[f"SPAC_{name}"],)
        for name, number in ACTIVATIONS.items()
        if f"SPAC_{name}" in TEXT_KEYS
    },
}


@dataclass(frozen=True)
class UdmfFormat(ActionFormat):
    """UDMF with ZDoom's extensions, which can store everything in map data."""

    name = "UDMF"
    line_flags = sum(LINE_FLAG_KEYS)
    has_text_fields = True

    def write(self, map_data: DoomMapData) -> dict[str, bytes]:
        sectors = map(self.with_zdoom_special, map_data.sectors)
        blocks = [
            f'namespace = "{NAMESPACE}";\n',
            *_blocks("vertex", map_data.vertices, VERTEX_KEYS),
            *_blocks("sector", sectors, SECTOR_KEYS),
            *_blocks("sidedef", map_data.sidedefs, SIDEDEF_KEYS),
            *_blocks("linedef", map_data.linedefs, LINEDEF_KEYS, _line_flags),
            *_blocks("thing", map_data.things, THING_KEYS, self._thing_flags),
        ]
        dialogue = map_data.dialogue
        return {
            "TEXTMAP": "\n".join(blocks).encode(ENCODING),
            **({} if dialogue is None else {"DIALOGUE": dialogue}),
            **self._script_lumps(map_data),
            "ENDMAP": b"",
        }

    def _thing_flags(self, thing: Thing, label: str) -> Iterable[str]:
        return _keys_of_bits(self.thing_flags(thing.flags), THING_FLAG_KEYS, label)


def _line_flags(line: Linedef, label: str) -> Iterable[str]:
    """Keys of the flags, and of what starts the action if there is one."""
    yield from _keys_of_bits(line.flags & ~ACTIVATION_MASK, LINE_FLAG_KEYS, label)
    if line.special:
        lowest_bit = ACTIVATION_MASK & -ACTIVATION_MASK
        yield from ACTIVATION_KEYS[(line.flags & ACTIVATION_MASK) // lowest_bit]


def _keys_of_bits(
    bits: int, keys: Mapping[int, tuple[str, ...]], label: str
) -> list[str]:
    if unknown := bits & ~sum(keys):
        raise ValueError(f"{label}: UDMF has no key for the flags {unknown:#x}")
    return [key for bit, names in keys.items() if bits & bit for key in names]


def _no_flags(entry: Any, label: str) -> Iterable[str]:
    return ()


def _blocks(
    kind: str,
    entries: Iterable[Any],
    keys: Mapping[str, Key],
    flags: Callable[[Any, str], Iterable[str]] = _no_flags,
) -> Iterator[str]:
    """One block of text for each entry, with the flags that it has."""
    for index, entry in enumerate(entries):
        label = f"{kind} {index}"
        values = field_values(entry, label)
        lines = [
            f"{keys[name].name} = {_literal(value, keys[name], f'{label} {name}')};\n"
            for name, value in values.items()
            if name in keys and value != keys[name].default
        ]
        extra = values.get("extra", {})
        lines += [f"{key} = true;\n" for key in flags(entry, label) if key not in extra]
        lines += [
            f"{key} = {_text(value, f'{label} {key}')};\n"
            for key, value in extra.items()
        ]
        yield f"{kind}\n{{\n{''.join(lines)}}}\n"


def _literal(value: Any, key: Key, label: str) -> str:
    if key.kind == TEXT:
        if not isinstance(value, str):
            raise TypeError(f"{label}: expected str, got {value!r}")
        return _text(value, label)
    if key.has_decimals and isinstance(value, float) and math.isfinite(value):
        check_number(math.floor(value), key.kind, label)
        return _text(value, label)
    return str(check_number(value, key.kind, label))


def _text(value: str | float | bool, label: str) -> str:
    if isinstance(value, str):
        if not _is_latin(value):
            raise ValueError(f"{label}: UDMF has no letters such as in {value!r}")
        return f'"{value.translate(ESCAPES)}"'
    if isinstance(value, bool):
        return str(value).lower()
    if not math.isfinite(value):
        raise ValueError(f"{label}: {value} is not a possible number")
    if isinstance(value, float):
        return np.format_float_positional(value, trim="0")
    return str(value)


def _is_latin(text: str) -> bool:
    try:
        text.encode(ENCODING)
    except UnicodeEncodeError:
        return False
    return True

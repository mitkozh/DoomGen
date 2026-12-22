"""The records of fixed size in which Doom and Hexen store maps."""

from __future__ import annotations

import struct
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from operator import index as whole_number
from typing import Any

NAME = "8s"
"""The code of a texture name, next to those that `struct` has for numbers."""
NO_SIDEDEF = 2**16 - 1


@dataclass(frozen=True)
class Record:
    """The fields of a record in their order, each with its code for `struct`."""

    fields: Mapping[str, str]

    @property
    def size(self) -> int:
        return struct.calcsize(self._layout)

    def pack(self, values: Mapping[str, Any], label: str) -> bytes:
        """Fields without a value are 0, and values without a field are left out."""
        stored = [
            _pack_name(values.get(name, ""), f"{label} {name}")
            if code == NAME
            else check_number(values.get(name, 0), code, f"{label} {name}")
            for name, code in self.fields.items()
        ]
        return struct.pack(self._layout, *stored)

    def unpack(self, data: bytes) -> Iterator[dict[str, Any]]:
        """The values of every complete record in a lump."""
        complete = len(data) // self.size * self.size
        for values in struct.iter_unpack(self._layout, data[:complete]):
            yield {
                name: _unpack_name(value) if isinstance(value, bytes) else value
                for name, value in zip(self.fields, values, strict=True)
            }

    @property
    def _layout(self) -> str:
        return "<" + "".join(self.fields.values())


_ARGUMENTS = {f"arg{index}": "B" for index in range(5)}
VERTEX = Record({"x": "h", "y": "h"})
SECTOR = Record(
    {
        "floor_height": "h",
        "ceiling_height": "h",
        "floor_texture": NAME,
        "ceiling_texture": NAME,
        "light_level": "H",
        "special": "H",
        "tag": "H",
    }
)
SIDEDEF = Record(
    {
        "x_offset": "h",
        "y_offset": "h",
        "upper_texture": NAME,
        "lower_texture": NAME,
        "middle_texture": NAME,
        "sector": "H",
    }
)
_ENDS = {"start_vertex": "H", "end_vertex": "H", "flags": "H"}
_SIDES = {"front_sidedef": "H", "back_sidedef": "H"}
DOOM_LINEDEF = Record({**_ENDS, "special": "H", "tag": "H", **_SIDES})
HEXEN_LINEDEF = Record({**_ENDS, "special": "B", **_ARGUMENTS, **_SIDES})
_PLACE = {"x": "h", "y": "h"}
_KIND = {"angle": "H", "type": "H", "flags": "H"}
DOOM_THING = Record({**_PLACE, **_KIND})
HEXEN_THING = Record(
    {"tid": "H", **_PLACE, "height": "h", **_KIND, "special": "B", **_ARGUMENTS}
)


def check_number(value: Any, code: str, label: str) -> int:
    """`value`, if it is a whole number that fits the type with a `struct` code."""
    if isinstance(value, bool) or not hasattr(value, "__index__"):
        raise TypeError(
            f"{label}: expected int, got {type(value).__name__} ({value!r})"
        )
    bits = 8 * struct.calcsize(f"<{code}")
    low = -(2 ** (bits - 1)) if code.islower() else 0
    high = low + 2**bits - 1
    number = whole_number(value)
    if not low <= number <= high:
        raise ValueError(
            f"{label}: {value} is outside the {bits}-bit range {low} to {high}"
        )
    return number


def _pack_name(name: str, label: str) -> bytes:
    size = struct.calcsize(NAME)
    if len(name) > size or not name.isascii():
        raise ValueError(f"{label}: {name!r} is not a name of up to {size} letters")
    return name.upper().encode("ascii")


def _unpack_name(name: bytes) -> str:
    return name.partition(b"\0")[0].decode("ascii", "ignore").upper()

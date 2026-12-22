"""The formats that store every part of a map as a record of fixed size."""

from __future__ import annotations

import struct
from abc import abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import zip_longest
from typing import TYPE_CHECKING, Any, SupportsIndex

from doomgen.engine import ACTIONS, FLAGS, LINE_TYPES
from doomgen.engine.actions import FOR_MONSTERS, Action, Activation, Trigger
from doomgen.engine.generalized import find_generalized
from doomgen.engine.things import ALL_MODES, ALL_SKILLS, ThingFlags
from doomgen.wad.formats.base import ActionFormat, MapFormat, field_values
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
    check_number,
)

if TYPE_CHECKING:
    from doomgen.wad.mapdata import DoomMapData, Linedef, Sector, Thing

DOOM_MODES = {
    ThingFlags.SINGLE: FLAGS["BTF_NOTSINGLE"],
    ThingFlags.COOPERATIVE: FLAGS["BTF_NOTCOOPERATIVE"],
    ThingFlags.DEATHMATCH: FLAGS["BTF_NOTDEATHMATCH"],
}
"""Doom format has a bit for every game mode without the thing."""
SAME_FLAGS = ALL_SKILLS | ThingFlags.AMBUSH
"""Those with the same bits in Doom format."""
DOOM_LINE_FLAGS = 2 * FLAGS["ML_MAPPED"] - 1
"""All bits up to the last one in Doom."""
NO_SCRIPTS = struct.pack("<4s3I", b"ACS", 8, 0, 0)
"""An empty BEHAVIOR lump, by which the engine recognizes Hexen format."""


@dataclass(frozen=True)
class BinaryFormat(MapFormat):
    def write(self, map_data: DoomMapData) -> dict[str, bytes]:
        lumps = {
            "THINGS": [
                self._thing(_with_angle(thing), f"thing {index}")
                for index, thing in enumerate(map_data.things)
            ],
            "LINEDEFS": [
                self._linedef(_with_sides(line), f"linedef {index}")
                for index, line in enumerate(map_data.linedefs)
            ],
            "SIDEDEFS": [
                _pack(SIDEDEF, sidedef, f"sidedef {index}")
                for index, sidedef in enumerate(map_data.sidedefs)
            ],
            "VERTEXES": [
                _pack(VERTEX, vertex, f"vertex {index}")
                for index, vertex in enumerate(map_data.vertices)
            ],
            "SECTORS": [
                self._sector(sector, f"sector {index}")
                for index, sector in enumerate(map_data.sectors)
            ],
        }
        return {name: b"".join(records) for name, records in lumps.items()}

    def _sector(self, sector: Sector, label: str) -> bytes:
        return _pack(SECTOR, sector, label)

    @abstractmethod
    def _linedef(self, line: Linedef, label: str) -> bytes: ...

    @abstractmethod
    def _thing(self, thing: Thing, label: str) -> bytes: ...


@dataclass(frozen=True)
class DoomFormat(BinaryFormat):
    """Doom's own format, for maps without scripts."""

    name = "Doom"
    line_flags = DOOM_LINE_FLAGS
    has_scripts = False
    has_thing_actions = False

    def set_action(self, line: Linedef, action: Action, trigger: Trigger) -> None:
        found = self._find_line_type(action, trigger)
        if found is None:
            raise ValueError(
                f"{self.name} format has no line type for {action} with {trigger}; "
                "UDMF can combine all actions and triggers"
            )
        line.special, line.tag = found

    def _find_line_type(
        self, action: Action, trigger: Trigger
    ) -> tuple[int, int] | None:
        """Number and tag for a line with this action."""
        irrelevant = FOR_MONSTERS if action.lock else 0  # Monsters have no keys.
        for number, line_type in LINE_TYPES.items():
            is_started = not (line_type.flags ^ trigger.flags) & ~irrelevant
            if line_type.action == action.name and is_started:
                tag = _find_tag(line_type.arguments, action.numbers)
                if tag is not None:
                    return number, tag
        return None

    @staticmethod
    def thing_flags(flags: int) -> int:
        known = SAME_FLAGS | ALL_MODES | ThingFlags.FRIENDLY
        if lost := flags & ~known:
            name = ThingFlags(lost).name or f"{lost:#x}"
            raise ValueError(f"Doom format has no flag {name} of things")
        stored = int(flags & SAME_FLAGS)
        if flags & ThingFlags.FRIENDLY:
            stored |= FLAGS["BTF_FRIENDLY"]
        if modes := flags & ALL_MODES:
            stored |= sum(bit for mode, bit in DOOM_MODES.items() if not modes & mode)
        return stored

    @staticmethod
    def read_thing_flags(stored: int) -> int:
        """The `ThingFlags` for what Doom format stores."""
        if stored & FLAGS["BTF_BADEDITORCHECK"]:
            stored &= SAME_FLAGS | FLAGS["BTF_NOTSINGLE"]
        flags = stored & SAME_FLAGS
        if stored & FLAGS["BTF_FRIENDLY"]:
            flags |= ThingFlags.FRIENDLY
        for mode, bit in DOOM_MODES.items():
            if not stored & bit:
                flags |= mode
        return int(flags)

    def _linedef(self, line: Linedef, label: str) -> bytes:
        return _pack(DOOM_LINEDEF, line, label)

    def _thing(self, thing: Thing, label: str) -> bytes:
        thing = replace(thing, flags=self.thing_flags(thing.flags))
        return _pack(DOOM_THING, thing, label)


@dataclass(frozen=True)
class BoomFormat(DoomFormat):
    """Doom's format with what Boom adds, which all later engines read as well."""

    name = "Boom"

    def set_action(self, line: Linedef, action: Action, trigger: Trigger) -> None:
        if trigger.activation is not Activation.USE_THROUGH:
            super().set_action(line, action, trigger)
            return
        super().set_action(line, action, replace(trigger, activation=Activation.USE))
        line.flags |= FLAGS["ML_PASSUSE_BOOM"]

    def _find_line_type(
        self, action: Action, trigger: Trigger
    ) -> tuple[int, int] | None:
        fixed = super()._find_line_type(action, trigger)
        return fixed or find_generalized(action, trigger)


@dataclass(frozen=True)
class HexenFormat(ActionFormat, BinaryFormat):
    """Hexen's format as extended by ZDoom, for maps with scripts."""

    name = "Hexen"
    line_flags = (
        DOOM_LINE_FLAGS | FLAGS["ML_BLOCK_PLAYERS"] | FLAGS["ML_BLOCKEVERYTHING"]
    )
    highest_argument = 2**8 - 1

    def set_action(self, line: Linedef, action: Action, trigger: Trigger) -> None:
        if trigger.activation is Activation.ANY_WALK:
            # Its number stands for shots and projectiles here.
            raise ValueError(f"{self.name} format has no trigger {trigger.activation}")
        super().set_action(line, action, trigger)

    def write(self, map_data: DoomMapData) -> dict[str, bytes]:
        scripts = self._script_lumps(map_data) or {"BEHAVIOR": NO_SCRIPTS}
        return super().write(map_data) | scripts

    def _sector(self, sector: Sector, label: str) -> bytes:
        return super()._sector(self.with_zdoom_special(sector), label)

    def _linedef(self, line: Linedef, label: str) -> bytes:
        if line.tag:
            line = self._with_line_id(line, label)
        return _pack(HEXEN_LINEDEF, line, label)

    def _thing(self, thing: Thing, label: str) -> bytes:
        thing = replace(thing, flags=self.thing_flags(thing.flags))
        return _pack(HEXEN_THING, thing, label)

    @staticmethod
    def _with_line_id(line: Linedef, label: str) -> Linedef:
        """Store the tag of a line without an action as its id."""
        tag = check_number(line.tag, "H", f"{label} tag")
        if line.special or any(line.args):
            raise ValueError(
                f"{label}: Hexen format has no field for tag {tag} of a line with "
                "an action; use UDMF, or pass the tag as an argument of the action"
            )
        high, low = divmod(tag, 256)
        action = ACTIONS["Line_SetIdentification"].number
        return replace(line, special=action, args=(low, 0, 0, 0, high))


def _find_tag(pattern: Sequence[str], arguments: Sequence[int]) -> int | None:
    """Tag with which a line type gives `arguments`, or None if it cannot."""
    tag = None
    for expected, argument in zip_longest(pattern, arguments, fillvalue=0):
        if expected == "tag" and tag is None:
            tag = argument
        elif argument != (tag if expected == "tag" else int(expected)):
            return None
    return tag or 0


def _with_sides(line: Linedef) -> Linedef:
    """Replace the missing sides of a line, given as -1."""
    front, back = (
        NO_SIDEDEF if side == -1 else side
        for side in (line.front_sidedef, line.back_sidedef)
    )
    return replace(line, front_sidedef=front, back_sidedef=back)


def _with_angle(thing: Thing) -> Thing:
    """Turn a negative angle of a thing into its positive equivalent."""
    if isinstance(thing.angle, SupportsIndex) and thing.angle < 0:
        return replace(thing, angle=thing.angle % 360)
    return thing


def _pack(record: Record, entry: Any, label: str) -> bytes:
    return record.pack(field_values(entry, label), label)

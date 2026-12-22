"""What map formats have in common."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass, fields, replace
from typing import TYPE_CHECKING, Any, ClassVar

from doomgen.engine.actions import TRIGGER_FLAGS, Action, Trigger
from doomgen.engine.sectors import to_zdoom
from doomgen.engine.things import ALL_MODES
from doomgen.storage import Storable
from doomgen.wad.records import check_number

if TYPE_CHECKING:
    from doomgen.wad.mapdata import DoomMapData, Linedef, Sector

MAX_ARGUMENTS = 5


@dataclass(frozen=True)
class MapFormat(Storable):
    """Writes map data and gives it the meaning it has in Doom format.

    `SectorSpecial` and `ThingFlags` work in every format.
    """

    name: ClassVar[str]
    has_scripts: ClassVar[bool]
    """Whether maps can contain compiled scripts."""
    has_thing_actions: ClassVar[bool]
    """Whether things have ids, heights and actions, as moving walls need."""
    highest_argument: ClassVar[int] = 2**31 - 1
    """The limit for tags and other numbers in actions."""
    line_flags: ClassVar[int]
    """All `LinedefFlags` that it can store."""
    has_text_fields: ClassVar[bool] = False
    """Whether maps can have the `extra` fields of map data."""

    @abstractmethod
    def set_action(self, line: Linedef, action: Action, trigger: Trigger) -> None:
        """Let `trigger` start `action` on a finished line.

        Raises `ValueError` if the format cannot express it.
        """

    @staticmethod
    @abstractmethod
    def thing_flags(flags: int) -> int:
        """What the format stores for `ThingFlags`.

        Raises `ValueError` if it has no place for one of them.
        """

    @abstractmethod
    def write(self, map_data: DoomMapData) -> dict[str, bytes]:
        """Lumps of the finished map by name, without nodes."""


@dataclass(frozen=True)
class ActionFormat(MapFormat):
    """A format whose lines have an action with arguments and a trigger."""

    has_scripts = True
    has_thing_actions = True

    def set_action(self, line: Linedef, action: Action, trigger: Trigger) -> None:
        line.special, line.args = action.number, action.numbers
        line.flags = line.flags & ~TRIGGER_FLAGS | trigger.flags

    @staticmethod
    def with_zdoom_special(sector: Sector) -> Sector:
        """The sector with ZDoom's number for its type."""
        extra = dict(sector.extra)
        number = check_number(sector.special, "H", "sector special")
        special = extra.pop("special", to_zdoom(number))
        return replace(sector, special=special, extra=extra)

    @staticmethod
    def thing_flags(flags: int) -> int:
        return int(flags if flags & ALL_MODES else flags | ALL_MODES)

    @staticmethod
    def _script_lumps(map_data: DoomMapData) -> dict[str, bytes]:
        if map_data.behavior is None:
            return {}
        found = {"BEHAVIOR": map_data.behavior}
        if map_data.scripts is not None:
            found["SCRIPTS"] = map_data.scripts.encode("utf-8") + b"\0"
        return found


def field_values(entry: Any, label: str) -> dict[str, Any]:
    """Fields of an entry by name, with its arguments as arg0 to arg4."""
    values = {field.name: getattr(entry, field.name) for field in fields(entry)}
    args = values.pop("args", ())
    if len(args) > MAX_ARGUMENTS:
        raise ValueError(
            f"{label}: {len(args)} arguments given, at most {MAX_ARGUMENTS} are possible"
        )
    return values | {f"arg{index}": value for index, value in enumerate(args)}

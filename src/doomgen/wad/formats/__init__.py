"""The map formats of the engine: how each one writes a map."""

from doomgen.wad.formats.base import MapFormat
from doomgen.wad.formats.binary import BoomFormat, DoomFormat, HexenFormat

DOOM = DoomFormat()
BOOM = BoomFormat()
HEXEN = HexenFormat()

__all__ = [
    "DOOM",
    "BOOM",
    "HEXEN",
    "BoomFormat",
    "DoomFormat",
    "HexenFormat",
    "MapFormat",
]

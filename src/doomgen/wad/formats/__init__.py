"""The map formats of the engine: how each one writes a map."""

from doomgen.wad.formats.base import MapFormat
from doomgen.wad.formats.binary import BoomFormat, DoomFormat, HexenFormat
from doomgen.wad.formats.text import UdmfFormat

DOOM = DoomFormat()
BOOM = BoomFormat()
HEXEN = HexenFormat()
UDMF = UdmfFormat()

__all__ = [
    "DOOM",
    "BOOM",
    "HEXEN",
    "UDMF",
    "BoomFormat",
    "DoomFormat",
    "HexenFormat",
    "MapFormat",
    "UdmfFormat",
]

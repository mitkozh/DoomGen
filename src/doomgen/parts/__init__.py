"""Everything a `Map` can be made of. Subclass `Part` to add more."""

from doomgen.construction.areas import Style
from doomgen.parts.area import Area, AreaGroup, Void
from doomgen.parts.base import Group, Named, Part
from doomgen.parts.corridors import AutoPassage, Corridor, Ramp, Stairs
from doomgen.parts.doorways import Door, Doorway, Lift, Window
from doomgen.parts.passages import Connector, Grate, Opening, Openings, Passage

__all__ = [
    "Part",
    "Group",
    "Named",
    "Area",
    "AreaGroup",
    "Void",
    "Style",
    "Passage",
    "Opening",
    "Openings",
    "AutoPassage",
    "Connector",
    "Doorway",
    "Door",
    "Window",
    "Grate",
    "Lift",
    "Corridor",
    "Stairs",
    "Ramp",
]

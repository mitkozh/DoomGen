"""Everything a `Map` can be made of. Subclass `Part` to add more."""

from doomgen.construction.areas import Style
from doomgen.parts.area import Area, AreaGroup, Void
from doomgen.parts.base import Group, Named, Part

__all__ = [
    "Part",
    "Group",
    "Named",
    "Area",
    "AreaGroup",
    "Void",
    "Style",
]

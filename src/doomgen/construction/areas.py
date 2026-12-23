"""The look and the settings of areas."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Annotated, Any, TypeAlias

from doomgen.defaults import (
    CEILING_HEIGHT,
    CEILING_TEXTURE,
    FLOOR_TEXTURE,
    LIGHT_LEVEL,
    WALL_TEXTURE,
)
from doomgen.engine import SECTOR_TYPES, SectorSpecial
from doomgen.engine.limits import Count, Height, LightLevel, Number
from doomgen.engine.sectors import with_secret
from doomgen.shapes import XY
from doomgen.storage import Known, Matches, Role, Storable
from doomgen.wad.formats.text import EXTRA_FIELDS

Name: TypeAlias = Annotated[str, Role.NAME]
"""The name of an area."""
Names: TypeAlias = Name | tuple[Name, ...]
"""One area or several, or groups of them."""
NewName: TypeAlias = Annotated[Name, Matches(r".*\S.*", "a name")]
"""What something new is called, which cannot be nothing."""
Tag: TypeAlias = Annotated[Number | str, Role.NAME]
"""A number, or a name that the map gives a free number."""
Point: TypeAlias = Annotated[XY, Role.POINT]
Angle: TypeAlias = Annotated[int, Role.ANGLE]
"""In degrees; 0 is to the right and 90 up on a map."""
ThingKind: TypeAlias = Annotated[str | int, Role.THING]
"""A `ThingType` name, a class name or an editor number."""
Color: TypeAlias = Annotated[str, Matches("#[0-9a-fA-F]{6}", "a color like #ff8800")]

_LINE_BLOCKS = ("sidedef", "linedef")
_BLOCKS = ("sector", *_LINE_BLOCKS)
AreaFields: TypeAlias = Annotated[
    Mapping[str, Any],
    Known(
        "AreaFields",
        {k: v for block in _BLOCKS for k, v in EXTRA_FIELDS[block].items()},
    ),
]
"""Fields in text maps of a sector, or else of the lines around it."""
LineFields: TypeAlias = Annotated[
    Mapping[str, Any],
    Known(
        "LineFields",
        {k: v for block in _LINE_BLOCKS for k, v in EXTRA_FIELDS[block].items()},
    ),
]
"""Fields in text maps of lines, such as `blocksight`, or of both their sides."""

DAMAGE_TYPES = {
    (kind.damage, kind.interval): number
    for number, kind in SECTOR_TYPES.items()
    if kind.damage
}
DAMAGE_INTERVAL = SECTOR_TYPES[SectorSpecial.DAMAGE_5].interval


@dataclass(frozen=True)
class Damage(Storable):
    """Health that players on the floor lose; a negative `amount` heals them."""

    amount: int
    interval: Count = DAMAGE_INTERVAL
    """Tics until it happens again; a second has 35."""


@dataclass(frozen=True)
class Style(Storable):
    """Textures and lighting, reusable across parts."""

    floor_texture: str = FLOOR_TEXTURE
    ceiling_texture: str = CEILING_TEXTURE
    wall_texture: str = WALL_TEXTURE
    lower_texture: str | None = None
    """Texture below its floor, seen from lower neighbours."""
    upper_texture: str | None = None
    """Texture above openings to neighbours with a lower ceiling."""
    light_level: LightLevel = LIGHT_LEVEL
    middle_texture: str | None = None
    """Texture hanging in the openings to neighbours, seen from the area."""
    light_color: Color | None = None
    fog: Color | None = None
    """Color into which everything far away fades."""

    @property
    def flats(self) -> set[str]:
        """The names of the textures on floor and ceiling."""
        return {self.floor_texture, self.ceiling_texture} - {"-"}

    @property
    def wall_textures(self) -> set[str]:
        """The names of the textures on walls."""
        used = {
            self.wall_texture,
            self.lower_texture,
            self.middle_texture,
            self.upper_texture,
        }
        return {texture for texture in used if texture and texture != "-"}

    @property
    def textures(self) -> set[str]:
        """The names of all textures in use."""
        return self.flats | self.wall_textures


@dataclass(frozen=True)
class AreaConfig:
    """Settings of the sector that an area becomes."""

    floor: Height = 0
    ceiling: Height = CEILING_HEIGHT
    style: Style = Style()
    special: Number = 0
    tag: Tag = 0
    damage: Damage | None = None
    is_secret: bool = False
    extra: AreaFields = field(default_factory=dict)

    @property
    def is_closed(self) -> bool:
        return self.ceiling <= self.floor

    @property
    def type(self) -> int:
        """The sector type; without a `special`, it can stand for the damage."""
        number = self.special or self._damage_type
        return with_secret(number) if self.is_secret else number

    @property
    def _damage_type(self) -> int:
        """The sector type that does the same damage, or 0."""
        if self.damage is None:
            return 0
        return DAMAGE_TYPES.get((self.damage.amount, self.damage.interval), 0)

    def fields(self, *blocks: str) -> dict[str, Any]:
        """What only text maps store, for some kinds of blocks or for all."""
        found = select_fields(self.extra, *(blocks or _BLOCKS))
        if blocks and "sector" not in blocks:
            return found
        if self.damage and (self.special or not self._damage_type):
            found["damageamount"] = self.damage.amount
            found["damageinterval"] = self.damage.interval
        if self.style.light_color:
            found["lightcolor"] = int(self.style.light_color[1:], 16)
        if self.style.fog:
            found["fadecolor"] = int(self.style.fog[1:], 16)
        return found


def select_fields(extra: Mapping[str, Any], *blocks: str) -> dict[str, Any]:
    """The fields for some kinds of blocks; each belongs to the first that has it."""
    return {
        name: value
        for name, value in extra.items()
        if next(block for block in _BLOCKS if name in EXTRA_FIELDS[block]) in blocks
    }


def names_in(names: str | Iterable[str]) -> tuple[str, ...]:
    """Every name, also if there is only one that is not in a tuple."""
    return (names,) if isinstance(names, str) else tuple(names)

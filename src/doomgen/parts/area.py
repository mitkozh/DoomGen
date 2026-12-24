"""The rooms of a map, and the solid rock between them."""

from __future__ import annotations

from dataclasses import dataclass, field

from shapely.geometry import MultiPolygon, Polygon

from doomgen.construction.areas import (
    AreaConfig,
    AreaFields,
    Damage,
    Names,
    NewName,
    Style,
    Tag,
    names_in,
)
from doomgen.construction.motions import Heights, Moves
from doomgen.construction.site import Site
from doomgen.defaults import CEILING_HEIGHT
from doomgen.engine.limits import Height, Number
from doomgen.geometry.arrangement import AreaMode
from doomgen.geometry.styles import GeometryStyle
from doomgen.parts.base import Part


@dataclass(frozen=True)
class Area(Part):
    """A named space; where areas overlap, later ones are cut out of earlier ones.

    `geometry` overrides the map's geometry for this area only. With the mode
    `claim_void`, the area only takes space that no earlier one uses.
    """

    name: NewName
    outline: Polygon | MultiPolygon
    floor: Height = 0
    ceiling: Height = CEILING_HEIGHT
    style: Style = Style()
    special: Number = 0
    """A `SectorSpecial`, such as one of the lights, or another number from Boom.

    Those that only ZDoom has go into `extra`, as `{"special": 26}`.
    """
    tag: Tag = 0
    geometry: GeometryStyle | None = None
    mode: AreaMode = "overwrite"
    must_reach: bool = True
    """Whether to warn if players cannot get there."""
    damage: Damage | None = None
    moves: Heights | None = None
    """Where scripts move the floor to, for the checks."""
    is_secret: bool = False
    """Whether finding it counts as a secret."""
    extra: AreaFields = field(default_factory=dict)
    """Fields of text maps (UDMF) for its sector, or else for the lines around it."""

    def shape(self, site: Site) -> None:
        config = AreaConfig(
            self.floor,
            self.ceiling,
            self.style,
            self.special,
            self.tag,
            self.damage,
            self.is_secret,
            self.extra,
        )
        if self.moves:
            site.move(self, self.name, Moves(self.moves))
        site.reserve(
            self,
            self.name,
            self.outline,
            config,
            self.geometry,
            self.mode,
            self.must_reach,
        )

    def __str__(self) -> str:
        return f"Area {self.name}"


@dataclass(frozen=True)
class AreaGroup(Part):
    """A name for several areas together.

    Parts that go to many areas, such as `ScatteredThings`, take it like that of an
    area.
    """

    name: NewName
    areas: Names

    def shape(self, site: Site) -> None:
        site.group(self, self.name, names_in(self.areas))

    def __str__(self) -> str:
        return f"AreaGroup {self.name}"


@dataclass(frozen=True)
class Void(Part):
    """Solid rock, which is cut out of all areas."""

    outline: Polygon | MultiPolygon

    def shape(self, site: Site) -> None:
        site.cut(self.outline)

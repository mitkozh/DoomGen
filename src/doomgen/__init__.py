"""Procedural Doom map generation: exact polygon walls plus Voronoi-based placement."""

__version__ = "0.1.0"

from doomgen.abstraction.layout import (
    Area,
    AreaConfig,
    ConnectionType,
    LayoutGraph,
    Transform,
)
from doomgen.builder import ProceduralMapBuilder
from doomgen.doom.things import ThingType
from doomgen.doom.translator import MapTranslator
from doomgen.doom.wad import DoomMapData, WADWriter, run_zdbsp
from doomgen.geometry.arrangement import PolygonLayout
from doomgen.geometry.shapes import as_polygon, circle, rect, regular_polygon, ring

__all__ = [
    "LayoutGraph",
    "Area",
    "AreaConfig",
    "Transform",
    "ConnectionType",
    "rect",
    "circle",
    "ring",
    "regular_polygon",
    "as_polygon",
    "PolygonLayout",
    "WADWriter",
    "DoomMapData",
    "run_zdbsp",
    "MapTranslator",
    "ThingType",
    "ProceduralMapBuilder",
]
